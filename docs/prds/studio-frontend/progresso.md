# Progresso — Studio Frontend

Formato simples por rodada: data, fase, feito, testes, gates, pendências.

## 2026-12-14 — F0 (spike) + F2 (`decide`)

### Feito

- **Q1 fechada (F0):** layout no repo = pasta top-level `desktop/` (irmã de
  `website/`, fora de `app/` Python). Scaffold completo criado:
  frontend React/Vite (`desktop/package.json`, `vite.config.ts`,
  `src/main.tsx`, `src/App.tsx` — janela + sidebar vazia + 1 botão) e
  casca Tauri 2/Rust (`desktop/src-tauri/Cargo.toml`, `build.rs`,
  `tauri.conf.json`, `capabilities/default.json`, `src/lib.rs`, ícones
  placeholder). Nenhum arquivo existente tocado pela F0.
- **Ponte allowlistada (Rust):** único spawn = `clippia scraper tick
  --dry-run` com args fixos no Rust (`run_tick_dry_run`, mede
  `elapsed_ms`); única leitura = fixtures allowlistadas
  (`ler_fixture`: `index.yaml` da prateleira real `data/campaigns/` se
  existir, senão `desktop/fixtures/index.yaml`; `run-fixture.json`).
  Sem servidor HTTP local, sem Python embutido, sem tela real do Studio.
- **F2 `decide`:** `clippia scraper decide <external_id> aprovar|rejeitar
  [--destino tipo/influenciador/campanha] [--dry-run]` em
  `app/factories/scraper/cli.py` (`cmd_decide` + registro no parser,
  destino validado reusando `_segmento_destino`); escrita em
  `app/scraper/shelf.py` (`aplicar_decisao`, ao lado de
  `garantir_decisao`): idempotente (mesma decisão = arquivo
  byte-idêntico, `decided_at` preservado), decisão nova muda só
  `status`/`decided_at` (+ `destino` quando passado) preservando
  `reason`/demais campos, escrita atômica (`vault._atomic_write` via
  writer), pasta inexistente/ilegível = erro nomeado com zero escrita.
  Testes em `app/tests/test_scraper_decide.py` (8 testes).
- **PRD:** status → "aprovado — em implementação (F0/F2, 2026-12-14)";
  Q1 fechada com `desktop/`; nota do spike em §6.1.

### Testes

- `clippia --compact scraper decide --help` — subcomando registrado
  (`aprovar|rejeitar`, `--destino`, `--dry-run`).
- Suíte do scraper isolada: `py -3.12 -m unittest discover -s app/tests
  -p "test_scraper_*.py"` → **282 testes OK** (inclui os 8 novos do
  `decide`: idempotência por sha1, aprovar→rejeitar preservando
  destino/reason, inexistente, destino inválido, dry-run zero escrita
  por hash antes/depois).
- Suíte completa `clippia --compact test` → 1697 testes, **1 falha +
  1 erro pré-existentes alheios** em `podcasts/elegant`
  (`test_recipe_families` KeyError `extends`; `test_render_snapshots`
  golden `loudnorm` −13.7 vs −14) — arquivos untracked anteriores a
  esta rodada (`app/factories/edit/recipes/podcasts/elegant/` etc.),
  fora do escopo F0/F2.
- Dry-run que o botão spawna: `clippia --compact scraper tick
  --dry-run` → `dry_run`, contadores zerados, `index.yaml mudaria`;
  `data/campaigns/` continua ausente (zero escrita conferida).
- Frontend do scaffold: `npm install --prefix desktop` + `npm run
  build --prefix desktop` (`tsc && vite build`) → **OK** (vite 5.4.21).
- `graphify update .` — ver resultado registrado no retorno da rodada.

### Gates

- **G0.1 BLOCKER** — protótipo Tauri não compilado/executado: Rust
  ausente nesta máquina/sessão (abaixo). O spawn foi provado só via
  CLI direto (dry-run acima), não pelo botão.
- **G0.2 BLOCKER** — leitura via protótipo não provada (mesmo motivo);
  fixtures `index.yaml` + `runs/run-fixture.json` existem e o comando
  Rust `ler_fixture` está implementado, sem verificação de build.
- **G0.3 PARCIAL** — nota do spike registrada (PRD §6.1 + aqui), mas
  spawn+leitura pelo Rust **não** provados em ≤2 sessões por falta de
  toolchain; redução de escopo da ponte já aplicada (allowlist mínima:
  1 spawn fixo + 2 leituras allowlistadas). Casca Tauri 2/Rust mantida
  (sem fallback Electron, D4).
- **G0.4 PASSA (parcial de escopo)** — pasta `desktop/` criada; F0 não
  tocou arquivo existente (as modificações em `app/.../cli.py` e
  `app/scraper/shelf.py` são da F2, e `app/core/settings.py` já estava
  modificado/conflitante — intocado).
- **G2.1–G2.4 PASSA** — cobertos pelos 8 testes novos (sha1 idêntico e
  `decided_at` preservado; troca preserva `destino`; dry-run hash
  idêntico; inexistente/destino inválido = erro nomeado, zero escrita).
- **G2.5 PARCIAL** — suíte do scraper verde (282 OK); suíte completa
  com 2 falhas pré-existentes alheias (acima), não causadas por F2.
- **GG** — GG2: nada escrito em `bruto/`/`content/`/`Cortes/`/
  `data/campaigns/` (dry-run conferido; testes só em tmp). GG4: nenhum
  comando novo muda diretório por flag. GG5/GG6: scaffold sem campo de
  senha e sem nenhum spawn fora do allowlist (revisão de código; a
  auditoria em sessão do app depende do build — fica p/ quando G0.1
  passar). GG1/GG3: ver "Testes" (`graphify update .` no retorno).

### Bloqueio preciso (toolchain Rust)

- `cargo --version` / `rustc --version` → `CommandNotFoundException`
  (Rust não instalado/não no PATH).
- Tentativa de instalação: `winget install --id Rustlang.Rustup -e
  --scope user --accept-package-agreements --accept-source-agreements
  [--silent]` (duas vezes, com e sem `--silent`) → exit 1,
  "Nenhum instalador aplicável encontrado; consulte os logs para obter
  mais detalhes." (`winget search --id Rustlang.Rustup -e` encontra o
  pacote 1.29.3; máquina AMD64/X64.)

### Comandos exatos p/ verificar G0.1/G0.2 quando o Rust existir

```powershell
cd desktop
pnpm install
pnpm run tauri dev      # ou: cargo tauri dev
# na janela: ler as fixtures na abertura (sem spawn) e clicar
# "Run tick dry-run" -> conferir saída/contadores + elapsed_ms
pnpm run tauri build    # build do binário, se quiser o .exe
```

### Pendências

- Instalar Rust (via `rustup-init.exe` oficial ou corrigir o winget) e
  rodar os comandos acima p/ fechar G0.1/G0.2/G0.3 de verdade.
- Conflito alheio em `app/core/settings.py` no working tree: intocado
  (não resolvido nesta rodada).
- Commit: deixado p/ o orquestrador (esta rodada não commita).

## 2026-12-14 — Fixes da revisão da F2 (IMPLEMENTADOR-2)

### Fixes (3 itens)

1. **`--destino ""` engolido — FEITO:** guarda em `cmd_decide`
   (`app/factories/scraper/cli.py:835`) de `if destino_texto` p/
   `if destino_texto is not None`; `""` agora cai em `_destino_de_texto`
   e sai `destino_invalido` nomeado. Teste:
   `test_destino_vazio_erro_nomeado_zero_escrita` (via parser real,
   hash antes/depois).
2. **`OSError` cru sem traceback — FEITO:** `cmd_decide` captura
   `OSError` além de `ShelfError` e sai `falha_io` nomeado via
   `SystemExit` (`cli.py:876`, padrão do `promote`). Guarda mínima em
   `app/scraper/shelf.py:207-210` (`aplicar_decisao`): `decisao.yaml`
   existente não-arquivo (ex.: diretório) = `ShelfError decisao_ilegivel`
   antes de qualquer escrita — antes era lido como ausente por
   `is_file()` e explodia no `os.replace`. Testes:
   `test_decisao_yaml_como_diretorio_erro_nomeado_sem_traceback` e
   `test_oserror_na_escrita_vira_falha_io_sem_traceback` (mock).
3. **Race com o lock do tick — FEITO (respeitar) + RISCO ACEITO
   residual (adquirir), até a F4:**
   - Evidência: não havia helper reutilizável — o cadeado eram métodos
     privados de `_Tick` (`app/scraper/tick.py`, ex-`_ler_lock`/
     `_lock_fresco`/`_adquirir_lock`/`_liberar_lock`, acoplados a
     `result.run_id`/warnings/`dry_run` da instância) e `shelf.py` não
     tem lock nenhum. Adquirir/respeitar reusando `_Tick` exigiria
     instanciar um run inteiro só p/ ler o cadeado.
   - Feito (≤ cola pequena, lógica do tick intacta): leitura/frescor
     extraídos verbatim p/ funções de módulo `caminho_lock`/
     `ler_lock`/`lock_fresco` (`tick.py:237/242/265`, mesmo
     `runs/.tick.lock`, mesma janela simétrica por
     `config.lock_max_age_hours`); `_Tick._lock_path/_ler_lock/
     _lock_fresco` agora delegam (sem mudança de comportamento —
     suíte do tick verde na completa do scraper). `cmd_decide`
     (`cli.py:848-870`) consulta `lock_fresco` (config de
     `settings/scraper.yaml` via `load_scraper_config`, mesmo caminho
     do `cmd_tick`; `config=` injetável só p/ teste): fresco →
     `SystemExit tick_em_execucao`, zero escrita, sem esperar;
     velho/ausente → prossegue (takeover pela mesma regra de idade).
     Testes: `test_lock_fresco_tick_em_execucao_zero_escrita`
     (fixture em `runs/.tick.lock`, hash antes/depois) e
     `test_lock_velho_takeover_decide_prossegue`.
   - **Risco aceito (documentado, sem lock novo improvisado):** o
     `decide` NÃO adquire o cadeado — é check-then-write, então um
     tick que comece entre a checagem e a escrita atômica ainda
     corre em paralelo (janela curta; a escrita é atômica e o tick
     relê `decisao.yaml` na manutenção). Adquirir de verdade exigiria
     extrair `_adquirir_lock`/`_liberar_lock`/`_gravar_lock` (token =
     `run_id` do `TickResult`, warnings no result) — refatoração do
     tick além da cola permitida desta rodada. Condição de aceitação:
     **até a F4 a UI serializa as chamadas** (uma por vez); na F4,
     reavaliar adquirir o cadeado no `decide` junto da serialização.

### Testes

- Decide isolado: `test_scraper_decide.py` → **13 testes OK**
  (8 anteriores + 5 novos dos itens 1–3).
- Suíte scraper completa: `test_scraper_*.py` → **287 testes OK**
  (282 da rodada anterior + 5 novos; inclui tick com a extração do
  cadeado delegando).

### Registro adicional (só registro, sem corrigir agora)

- **F0 tem DOIS pré-requisitos de toolchain** (o registro da rodada
  anterior omitiu o segundo): (1) Rust/rustup (já registrado) **e
  (2) MSVC Build Tools** (toolchain C++ do Visual Studio — o linker
  `link.exe` que o Tauri/Rust precisa no Windows). Instalar Rust sem
  MSVC continua sem compilar o `desktop/`.
- **Débitos F3 já apontados:** CSP `null` em
  `desktop/src-tauri/tauri.conf.json:21`; raiz da prateleira hardcoded
  em `desktop/src-tauri/src/lib.rs:59` (`data/campaigns` relativo ao
  repo) em vez de vir de `settings/paths.yaml` (fonte única do
  restante do sistema). Só registro nesta rodada.
- Fora de escopo respeitado: `desktop/` intocado, sem regenerar
  `index.yaml` no `decide`, `app/core/settings.py` e dados reais
  intocados, sem tick real/clip/review. Sem commit.

## 2026-12-14 — Hardening final da F2 (IMPLEMENTADOR-3)

### Fixes (3 itens, ressalvas baixas do Revisor-2)

1. **Token `destino_invalido:` consistente — FEITO:**
   `_destino_de_texto` (`app/factories/scraper/cli.py`) agora prefixa
   `destino_invalido:` também nos ramos vindos de `_segmento_destino`
   (o `except` troca `scraper promote:` por
   `scraper decide: destino_invalido:`, mantendo o restante do texto —
   substrings dos testes anteriores seguem válidas; `_segmento_destino`
   do `promote` intocado). `--destino " / / "` (3 segmentos vazios após
   strip) sai nomeado em vez de "decisao.destino.tipo é obrigatório"
   sem token. Teste: `test_destino_so_espacos_erro_nomeado_zero_escrita`
   (hash antes/depois).
2. **Mesma guarda em `garantir_decisao` — FEITO, sem adaptação no tick:**
   `app/scraper/shelf.py`: `exists() and not is_file()` →
   `ShelfError decisao_ilegivel` antes de escrever (mesma guarda de
   `aplicar_decisao`); antes, `decisao.yaml` como diretório vazava
   `PermissionError` cru na escrita atômica. Verificado o ponto de
   chamada do tick: `garantir_decisao` só é chamada via
   `_persistir_coleta` (`app/scraper/tick.py:435`), e os dois únicos
   chamadores (`_refresh` e `_processar_card`) já envolvem
   `_persistir_coleta` em `except Exception` nomeando com `_codigo`
   (que extrai `exc.code`) — caminho limpo existente, nenhuma mudança
   no tick. Testes: `test_garantir_decisao_diretorio_no_lugar_erro_nomeado`
   (unitário: diretório intacto/vazio; ausente cria `candidata`;
   existente não é tocado) e
   `test_refresh_com_decisao_yaml_diretorio_vira_warning_nomeado`
   (`test_scraper_tick.py`: refresh vira
   `coleta_falhou:<id>:decisao_ilegivel`, `refresh_failed=1`, diretório
   intacto, sem exceção crua subindo).
3. **`OSError` na carga da config do `decide` — FEITO:** `cmd_decide`
   (`app/factories/scraper/cli.py`) agora captura `OSError` de
   `load_scraper_config` além de `ScraperConfigError` → `SystemExit
   falha_io` nomeado, mesmo padrão da escrita, sem traceback. Teste:
   `test_oserror_na_carga_da_config_vira_falha_io_sem_traceback` (mock
   de `load_scraper_config` levantando `OSError`, hash antes/depois).

### Testes

- `test_scraper_decide` → **16 testes OK** (13 anteriores + 3 novos).
- `test_scraper_tick` → **32 testes OK** (31 anteriores + 1 novo do
  item 2). Decide+tick juntos: 48 OK.
- Suíte scraper completa (`test_scraper_*.py`) → **291 testes OK**
  (287 da rodada anterior + 4 novos).

### Continua aceito (sem mudança nesta rodada)

- **Lock só consultado até a F4:** o `decide` respeita cadeado fresco
  do tick mas NÃO adquire o cadeado (check-then-write); aquisição fica
  para a F4, quando a UI serializa as chamadas (já registrado na
  rodada do IMPLEMENTADOR-2).
- **Clock não-datetime é só costura de teste:** o ramo do cadeado no
  `decide` só roda quando `momento` é `datetime`; relógio não-datetime
  (injeção de teste) pula a checagem por construção — comportamento
  deliberado, não caminho de produção.

### Fora de escopo respeitado

- `desktop/`/F0 intocados (sem cargo/tauri), sem lock novo no
  `decide`, `app/core/settings.py` intocado, sem tick real/clip/review,
  nada em `bruto/`/`.llc`/`Cortes/`/`data/campaigns/`. Sem commit.
- `graphify update .` rodado ao fim: grafo reconstruído (13976 nós,
  30486 arestas, 714 comunidades; `graphify-out/` atualizado).

## 2026-12-14 — Fechamento do G0 (build do protótipo F0)

### Toolchain final (verificada por comando direto, não presumida)

- Rust: `rustc 1.100.1 (20ddd0171 2026-11-25)` / `cargo 1.100.1
  (3acc79c0c 2026-11-05)` em `%USERPROFILE%\.cargo\bin` (sessões novas
  precisam de `$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"`).
- MSVC Build Tools 2022 em `C:\Program Files (x86)\Microsoft Visual
  Studio\2022\BuildTools`, MSVC **14.44.35207**: `link.exe`/`cl.exe` em
  `VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\` e `vcvars64.bat`
  presentes (Test-Path direto; `vswhere -find` segue vazio por quirks
  do catálogo, como já registrado pelo orquestrador).
- WebView2: chave `...\EdgeUpdate\Clients\{F3017226-...}` presente.
- Node `v24.22.3` / npm `11.19.1`; frontend builda com vite 5.4.21;
  crates resolvidos pelo cargo: tauri 2.13.1 / tauri-build 2.8.1.

### Comandos executados + resultados

1. `cd desktop && npm run build` → **OK** (`tsc && vite build`, 33
   módulos, `built in 1.25s`; gera `dist/index.html` +
   `assets/index-*.js` 144.01 kB gzip 46.40 kB).
2. `$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"; cargo build
   --manifest-path src-tauri/Cargo.toml` → **compilou**:
   `Finished dev profile target(s) in 4m 13s` (download de 377 pacotes
   + compilação completa), gerando
   `desktop/src-tauri/target/debug/clippia-studio.exe` (12.714.496
   bytes). O exit 1 dessa 1ª invocação foi artefato do PowerShell 5.1
   tratar stderr de comando nativo como erro (`NativeCommandError` no
   `Updating crates.io index`), não falha do cargo — re-execução via
   `cmd /c "...cargo build..."` → `Finished ... in 9.82s`, `EXIT=0`.
3. `npx tauri build --no-bundle` → **não executado** (desnecessário:
   o passo 2 já provou o binário; bundle/instalador fora de escopo).
4. Prova de execução: `Start-Process
   ...\target\debug\clippia-studio.exe` → PID 58544, após 6 s
   `HasExited=False`, `MainWindowTitle="Clippia Studio (F0 spike)"`,
   `Responding=True`; `CloseMainWindow()` → `True` e o processo saiu
   limpo em ≤3 s. **Nenhum clique automatizado** (proibido no escopo).
5. `git check-ignore -v` → `node_modules/`, `dist/`,
   `src-tauri/target/`, `src-tauri/gen/` ignorados pelo
   `desktop/.gitignore` (4/4). `Cargo.lock` foi gerado pelo cargo em
   `desktop/src-tauri/` (arquivo novo dentro de `desktop/`, esperado).

### Alterações de configuração do scaffold

- **Nenhuma.** Ícones placeholder já válidos (PNG 32×32, 128×128,
  512×512 + `.ico` 126 bytes), `frontendDist: "../dist"` e
  `devUrl: http://localhost:1420` (vite `strictPort 1420`) consistentes,
  `capabilities/default.json` mínima (`core:default`) suficiente. O
  build passou sem tocar `tauri.conf.json`/`capabilities`/Rust.

### Gates G0 (status honesto)

- **G0.1 PARCIAL** — protótipo **compila e abre** (evidência itens 2+4
  acima), mas o clique do botão **não** foi exercitado nesta rodada
  (automação de clique proibida no escopo). O spawn em si já estava
  provado via CLI na rodada F0 (`clippia scraper tick --dry-run` →
  `dry_run`, contadores zerados, zero escrita); falta a prova
  **pelo botão** (clique manual do usuário, passo-a-passo abaixo).
- **G0.2 PARCIAL** — fixtures existem (`desktop/fixtures/index.yaml`
  com 2 campanhas fixture; `runs/run-fixture.json` com
  `"discovered": 2`, `status: dry_run`) e o comando Rust
  `ler_fixture` está implementado e compilou; o app abre sem crash
  imediato. Mas a **renderização visual** dos contadores/nomes na tela
  não foi conferida (sem screenshot/clique nesta rodada) — conferência
  visual pendente no mesmo passo manual abaixo.
- **G0.3 PARCIAL** — registro do spike escrito (PRD §6.1 na rodada F0 +
  esta seção com toolchain, tempos 4m13s/9.82s e comandos exatos);
  redução de escopo já aplicada (allowlist mínima: 1 spawn fixo + 2
  leituras; casca Tauri 2/Rust mantida, D4). Fecha de vez quando o
  clique manual provar spawn+leitura pela ponte.
- **G0.4 PASSA** — layout `desktop/` criado; esta rodada **não tocou**
  nenhum arquivo existente fora de `desktop/` (nenhuma mudança de
  código/config em `desktop/` além dos artefatos de build ignorados e
  do `Cargo.lock` gerado) e só acrescentou esta seção ao
  `progresso.md`. Modificações pré-existentes alheias no working tree
  (ex.: `app/core/settings.py`) intocadas. Sem commit.
  `graphify update .` **não rodou**: nenhuma mudança de código-fonte
  em `desktop/` além de configuração/artefato de build (escopo item 4).

### Verificação manual pendente (1 clique — do usuário)

1. Abrir `desktop\src-tauri\target\debug\clippia-studio.exe`
   (janela "Clippia Studio (F0 spike)" deve aparecer).
2. Conferir que as caixas "Fixture: index.yaml" e
   "Fixture: runs/*.json" mostram conteúdo (2 campanhas fixture /
   `discovered: 2`), e **não** `carregando…` nem `erro ao ler fixture`
   (isso fecha o G0.2).
3. Clicar **1 vez** em `Run tick dry-run` e aguardar o spinner acabar.
4. Conferir a saída: linha `exit=... elapsed_ms=<n>` + texto do
   dry-run com contadores (isso fecha o G0.1; `elapsed_ms` é o tempo
   de spawn registrado em Rust).
5. Fechar a janela e reportar a linha `exit=/elapsed_ms=` (ou o erro
   nomeado, se o `clippia` não estiver no PATH da sessão).

### Débitos F3 mantidos (só registro, intocados)

- CSP `null` em `desktop/src-tauri/tauri.conf.json:21`.
- Raiz da prateleira hardcoded em `desktop/src-tauri/src/lib.rs:59`
  (`data/campaigns` relativo ao repo) em vez de `settings/paths.yaml`.
- Nada de `app/`, `bruto/`, `.llc`, `Cortes/`, `data/campaigns/`
  tocado; tick real não rodado (só o dry-run já provado via CLI).

## 2026-12-14 — F1 adaptador live do Edge pareado (código atrás da porta, SEM smoke live)

### Feito

- **Adaptador:** `app/scraper/browser_edge.py` — `EdgeBrowserProvider`
  implementa os 7 métodos de `BrowserProvider` (`ports.py:12`):
  `navigate` (sinaliza login/bot-check/2FA como `sessao_bloqueada`),
  `inner_text`, `links`, `wait_for`, `html`, `fetch_json` (GET sem payload /
  POST com payload, JSON parseado, HTTP≥400 e JSON inválido nomeados),
  `wait_for_text` (str ou sequência; timeout = `TimeoutError`).
  `contentrewards.py`/`discover.py` sem mudança de contrato.
- **Mecanismo escolhido (attach vs launch):** CDP em `127.0.0.1:9222`
  (config `browser.port`). Endpoint no ar → anexa pela `/json/version`,
  cria alvo NOVO `about:blank` (`Target.createTarget` +
  `attachToTarget` flatten) — nunca sequestra a aba aberta do usuário;
  fallback attach na 1ª página de `/json/list`. CDP fora → sobe
  `msedge.exe` (descoberto nos caminhos padrão; `browser.edge_exe`
  sobrescreve) com `--remote-debugging-port=<porta>` +
  `--user-data-dir=<browser.user_data_dir>` + `about:blank`, espera o
  endpoint e anexa. Launch exige `user_data_dir` explícito e **recusa o
  perfil principal** (`%LOCALAPPDATA%\Microsoft\Edge\User Data` →
  `browser_perfil_invalido`). `close()` fecha só o alvo criado e só
  encerra o Edge que o próprio adaptador subiu.
- **Transporte WS:** nenhum lib WS (`websockets`/`websocket-client`/
  `playwright`) importável no Python do `clippia`, e o repo não tem
  lockfile (deps declaradas em `pyproject.toml`); cliente WS mínimo
  **stdlib** atrás de `CdpTransport` injetável (handshake RFC6455 +
  frames com máscara/fragmentação/ping→pong, só `ws://` localhost).
  **Nenhuma dependência nova** (`pyproject.toml` intocado): o destino
  era localhost síncrono e a porta é síncrona — lib async só custaria
  install sem ganho. Sem transporte válido = `BrowserSessionError`
  nomeado, nunca modo quebrado silencioso.
- **Config:** seção `browser:` em `settings/scraper.yaml` +
  campos `browser_*` validados no loader (`config.py`, defaults:
  porta 9222, `user_data_dir ""` = só attach, `edge_exe ""`,
  `launch true`, startup 15s). Schema do loader não é estrito p/
  chaves desconhecidas, mas os campos novos ganharam validação nomeada.
- **Fiação:** `cmd_tick` (caminho normal sem injeção) constrói o
  adaptador via `construir_provider_edge(config)`; falha de sessão na
  construção degrada p/ `provider=None` → manutenção local +
  `skipped_browser_unavailable` (imprime `browser_indisponivel: <code>`),
  nunca traceback. Costura de teste `provider_factory` (não é flag);
  provider injetado continua tendo precedência. Falhas DURANTE a coleta
  reusam as traduções existentes do tick (`coleta_falhou:<id>:<code>`,
  `coleta_falhou:discover:discover_indisponivel` → status
  `skipped_browser_unavailable` quando nada foi coletado) — nenhum
  código novo sem consumidor.
- **Sem credencial:** nenhuma leitura de cookie/senha/login no código;
  sessão reusada é só a do Edge pareado do usuário (Q2 respondida p/
  F1: sinal = endpoint CDP na porta configurada + sonda de
  login/bot-check pós-navegação).

### Testes (execution real desta rodada, só fakes — sem rede/browser)

- `test_scraper_browser_edge.py` (novo): **21 testes OK** — transporte
  CDP roteado cobrindo os 7 métodos; `fetch_json` GET e POST com payload
  conferido no frame; `wait_for_text` sequência bilíngue + timeout;
  sessão fora → `browser_indisponivel`; launch com porta/perfil
  conferidos no comando + recusa do perfil principal; frames WS
  stdlib roundtrip (socketpair, mascarado/estendido); config válida/
  inválida; tick `--dry-run` com adapter fake = **zero escrita por
  hash da árvore** com `discovered=1 created=1`; `cmd_tick` com factory
  falhando = degradação nomeada sem traceback; `cmd_tick` com adapter
  fake cria pasta na prateleira temporária.
- Suíte scraper completa (`test_scraper_*.py`): **312 testes OK**
  (291 anteriores + 21 novos; o teste pré-existente
  `test_cmd_tick_sem_provider_so_faz_parte_local` agora injeta
  `provider_factory=lambda config: None` p/ ficar determinístico sem
  sondar localhost — asserções intactas).
- `data/campaigns/` continua ausente; nenhum tick real rodado;
  nenhum CDP contra o Edge real nesta rodada.

### Gates G1 (honesto)

- **G1.0 PENDENTE (usuário)** — sessão Edge pareada pronta é
  pré-condição do smoke abaixo; nenhuma confirmação registrada ainda.
- **G1.1 PARCIAL** — provado com fakes (construção falhando degrada
  p/ `skipped_browser_unavailable` + manutenção local, exit implícito
  0 no retorno do `cmd_tick`); prova real = passo 1 do runbook.
- **G1.2 NÃO PROVADO** — coleta real exige G1.0 (runbook passo 3).
- **G1.3 PARCIAL** — zero escrita provado por hash com adapter fake no
  arquivo novo; prova real = passo 2 do runbook.
- **G1.4 PASSA (revisão)** — adaptador sem senha/cookie-import/login;
  única menção a cookie é a docstring negando a importação.
- **G1.5 PASSA (scraper)** — 312 OK acima. Suíte completa
  `clippia --compact test`: 1730 testes, **2 falhas + 1 erro pré-existentes
  alheios** (golden `podcasts/elegant` em `test_render_snapshots` +
  tracking/postiz — working tree de outras sessões); re-execução crua
  `unittest discover` (1743 testes, 3F+14E) confirma: **zero falha em
  `test_scraper_*`/`browser_edge`** nas duas corridas.

### Runbook do smoke (NÃO executado — aguarda G1.0)

1. **Subir o Edge pareado** (janela dedicada, porta 9222, dir dedicado
   — NÃO é o perfil principal; se o pareamento atual já tiver um dir
   próprio, use o dele aqui E em `browser.user_data_dir`):

   ```powershell
   & "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="C:\Users\mathe\Videos\clipping\.clippia\edge-pareado" --no-first-run --no-default-browser-check https://contentrewards.com/c/discover
   ```

   Logar no Content Rewards **manualmente nessa janela** (nada de
   senha no código/terminal) e confirmar o **G1.0**. Opcional p/ o
   tick auto-subir o Edge quando ele estiver fechado: preencher
   `browser.user_data_dir` em `settings/scraper.yaml` com o mesmo dir
   (`launch: true` já é o default).
2. **Dry-run primeiro** (prova G1.3 + navegação/fetch sem escrever):

   > **Aviso — efeito colateral além da prateleira:** o dry-run NÃO é
   > leitura pura da prateleira. `cmd_tick` constrói o provider
   > (`construir_provider_edge` → `connect()`), então o dry-run **anexa
   > ao CDP criando um alvo `about:blank` próprio no Edge pareado — e,
   > se o CDP estiver fora com `launch: true` + `user_data_dir`
   > preenchidos, **sobe o Edge pareado** (janela própria, fecha no
   > `close()` do tick). Zero escrita vale p/ `data/campaigns/`; no Edge
   > pareado há aba/janela temporária. Sem sessão (`launch: false` ou
   > `user_data_dir` vazio, passo 4), degrada sem subir nada.

   Hash da árvore da prateleira **antes** do dry-run (G1.3) — rode este
   bloco na mesma sessão PowerShell e guarde `$antes` nela:

   ```powershell
   $raiz = "C:\Users\mathe\Videos\clipping\data\campaigns"
   function Hash-Arvore {
     if (-not (Test-Path $raiz)) { return "<ausente>" }
     ((Get-ChildItem $raiz -Recurse -File | Sort-Object FullName |
       ForEach-Object { "$($_.FullName.Substring($raiz.Length))`t$((Get-FileHash $_.FullName -Algorithm SHA256).Hash)" }) -join "`n")
   }
   $antes = Hash-Arvore; $antes   # "<ausente>" se a prateleira ainda não existe
   ```

   ```powershell
   clippia --compact scraper tick --dry-run
   ```

   Hash **depois** e comparação (mesma sessão, `$antes` preservado):

   ```powershell
   $depois = Hash-Arvore; $depois
   if ($antes -eq $depois) { "G1.3 OK: hashes idênticos" } else { "G1.3 FALHOU: prateleira mudou no dry-run" }
   ```

   Esperado: contadores de descoberta preenchidos (ou motivos RF20
   nomeados por card) e hashes idênticos acima. Se sair
   `sessao_bloqueada`/`discover_indisponivel`, a sessão da janela
   pareada não está válida.
3. **Tick real** (prova G1.2):

   ```powershell
   clippia --compact scraper tick
   ```

   Esperado: ≥1 pasta criada/atualizada sob `data/campaigns/` **ou**
   contadores de motivo nomeados por card, `index.yaml` regenerado,
   log do run em `data/campaigns/runs/*.json`.
4. **Sem sessão** (prova G1.1): fechar a janela do Edge pareado,
   editar `settings/scraper.yaml` pondo `launch: false` (linha exata
   atual → nova; `user_data_dir` vazio também serve, mas `launch: false`
   é a edição mínima e reversível):

   ```yaml
   # antes (settings/scraper.yaml:26)
     launch: true                      # sobe o Edge pareado se o CDP não responder (requer user_data_dir)
   # depois
     launch: false                     # sobe o Edge pareado se o CDP não responder (requer user_data_dir)
   ```

   Rodar `clippia --compact scraper tick` → `skipped_browser_unavailable`,
   manutenção local aplicada, exit 0. **Restaurar `launch: true` ao fim**
   deste passo. (Com `launch: true` + `user_data_dir` preenchido o tick
   **reabre** o Edge pareado — aí o honesto é `sessao_bloqueada` até você
   logar na janela dele.) Nota da rodada corretiva: sem sessão o tick
   também **não anexa mais nenhuma aba preexistente** de `/json/list`
   (fallback removido); sem alvo próprio criado por `createTarget`, não
   há `navigate`.

### Fixes da F1 (rodada corretiva pós-revisão)

- **Fix 1 [MÉDIA] — recusa do perfil principal completa**
  (`browser_edge.py:_subir_edge_pareado`): o caminho configurado passa por
  `expandvars`+`expanduser` **antes** de validar; recusa
  (`browser_perfil_invalido`) se o destino resolvido for igual **ou
  descendente** da raiz principal `%LOCALAPPDATA%\Microsoft\Edge\User Data`
  (`is_relative_to` após `resolve()` — pega `Default`, `Profile 1`,
  junction p/ o principal e relativo com `..`). Testes p/ os 7 casos
  recusados **sem chamar o launcher** (fake) + caminho legítimo fora do
  principal com `%LOCALAPPDATA%` expandido no comando.
- **Fix 2 [MÉDIA] — fallback de sequestro de aba eliminado**
  (`connect`/`_conectar_alvo_novo`, `_conectar_pagina_existente` removido):
  attach só via alvo próprio (`createTarget`+`attachToTarget`); falha →
  `browser_indisponivel` nomeado (causa encadeada), sem tocar aba alheia.
  Teste: `/json/list` cheio + `createTarget` falhando → `Page.navigate`
  nunca chamado, `/json/list` nem consultado.
- **Fix 3 [BAIXA] — WS nomeado + deadline total** (`StdlibWebSocketTransport.recv`,
  `_read_exactly`/`_read_ws_frame` com `deadline`): opcode ∉ {0,1,8,9,10}
  (ex.: binário=2) e UTF-8 inválido → `browser_protocolo_invalido`, nunca
  `UnicodeDecodeError`/concatenação crua; `recv` respeita **deadline total
  monotônico** (timeout = orçamento inteiro, trickle não renova).
  Regressões: mensagem >64KB fragmentada (FIN=0+continuações) com ping
  intercalado → recomposta + pong; envio mascarado >64KB; binário→nomeado;
  UTF-8 inválido→nomeado; trickle 1 byte/20ms estoura no prazo (~0,3s).
- **Fix 4 [BAIXA] — target órfão em falha parcial**
  (`_conectar_alvo_novo`): se `createTarget` sucedeu e etapa seguinte
  falhou, o `except` emite `Target.closeTarget` p/ o `target_id` criado
  antes de fechar o WS — retries do launch não empilham `about:blank`.
  Testes: falha em `Page.enable` → `closeTarget` 1× com o id certo;
  sucesso → nenhum close no connect (só o `close()` final).
- **Runbook corrigido** (acima): (a) hash G1.3 com PowerShell concreto
  (`Hash-Arvore` antes/depois do dry-run, comparação `$antes -eq $depois`);
  (b) passo sem sessão com a edição exata do YAML (`launch: false`,
  linha mostrada + restaurar no fim); (c) aviso explícito de que o
  dry-run anexa ao CDP/sobe o Edge pareado (constrói o provider) —
  efeito colateral além da prateleira.
- **Validação desta rodada:** `test_scraper_browser_edge` **32 testes OK**
  (21 + 11 novos); `test_scraper_tick`+`test_scraper_decide` **48 OK**;
  suíte `test_scraper_*.py` **323 testes OK** (312 + 11). Sem Edge real,
  sem tick real; `data/campaigns/` continua ausente; `graphify update .`
  ao fim; sem commit.
- **Ressalvas não-bloqueantes registradas (fora de escopo, não corrigidas):**
  substring `sessao_bloqueada` na sonda de login; `wait_for` podendo
  estourar p/ `browser_timeout` em vez de timeout de seletor; `edge_exe`
  configurável arbitrário sem allowlist de caminho.

### Pendências / riscos

- Smoke real (G1.0→G1.2/G1.3/G1.1 reais) aguarda o usuário; o
  mecanismo CDP real (Edge versão atual, `/json/version`,
  `Target.attachToTarget` flatten) só se confirma no passo 2.
- `app/core/settings.py` (conflito alheio) e `desktop/` intocados.
  Sem commit. `graphify update .` rodado ao fim (registrado no retorno).

## 2026-12-14 — F3 primeira tela Campaigns completa, read-only + Refresh (IMPLEMENTADOR)

### Feito

- **Casca/tela (`desktop/src/App.tsx` + `App.css`, reescritos):** sidebar
  264px recolhível (72px) com tokens dark do PRD (`--bg #141413`,
  `--card #191918`, `--raised #1f1f1e`, `--text #ededeb`, `--dim #9a9a97`,
  acento `#ff4122`) + tema claro local; Inter Tight/Inter (pilha do sistema,
  sem fonte de rede); toggle de tema persistido em `localStorage`
  (`clippia-studio-tema`, só UI); H1 de saudação por horário (Bom dia/
  Boa tarde/Boa noite). Sidebar: CTA "Discover campaigns" (dispara o
  Refresh), WORKSPACE (Campaigns ativa c/ badge = candidatas do índice;
  Clips/Effects/Settings inertes), CAMPAIGNS (promovidas detectadas sob
  `roots.saida`/Cortes por `documentos/campanha.yaml`, teto 50 nomes +
  "Open shelf folder" inerte), TICK HISTORY (últimos 5 `runs/*.json`:
  hora, status, contadores-chave, warnings no tooltip), rodapé com card
  de status da prateleira/sessão (substitui Credits) + perfil local
  mascarado (sem credencial).
- **Main:** busca por termo (default de `settings/scraper.yaml`, editável
  só na sessão — nota na tela diz que o tick usa o YAML; filtra a lista,
  não vai ao backend), chips RF20 somente-leitura do YAML (CPM mín,
  restante mín, progresso máx, status) + engrenagem inerte (abrir no
  Explorer é F4), pill de sessão com os 4 estados nomeados por sinais
  locais reais (tick da sessão/lock fresco > `vault_locked` nos runs >
  sonda TCP/HTTP `127.0.0.1:<browser.port>` > sem sessão), botão
  **Refresh now**. Lista de `index.yaml` enriquecida no Rust: capa
  (`capa.*` → data URI com sniff de magic + teto 2 MB, id validado —
  traversal = warning nomeado), título, agência/categoria, CPM máx,
  restante + barra de progresso, participantes, status canônico, idade/
  `stale` recalculado por `stale_after_hours` da config, selo de decisão;
  card agrupado prova pelo `group_match_divergente` em
  `warnings[]` do `atual.json` (ou flag explícita do índice) e mostra só
  o selo "números do grupo — ver detalhe" (nenhum número de grupo
  apresentado como da campanha); `warnings[]` visíveis na linha.
  Ações por linha presentes e **inertes** (Approve campaign/Reject
  campaign/Brief/Open folder — clique não spawna nada); Promote
  desabilitado com tooltip "F11 pendente" de sempre.
- **Refresh now (RF7):** `scraper tick --dry-run` → modal com resumo de
  contadores parseado da saída → "Confirmar tick real" spawna o tick
  (guarda Rust anti-duplo `tick_em_execucao`) → progresso por polling
  ≥1s (1,5s) de `ler_estado`/`runs/*.json` com botão desabilitado → fim
  em modal com contadores ou erro nomeado com próxima ação humana
  (`skipped_locked`, `skipped_browser_unavailable`, `vault_locked`,
  `spawn_falhou`).
- **Estados obrigatórios:** skeleton; empty state de estreia (RF8:
  "Nenhuma campanha na prateleira ainda" + "Run discovery dry-run");
  erro de leitura nomeado com próxima ação e botão de retry.
- **Rust (`desktop/src-tauri/src/lib.rs` reescrito) — allowlist final
  F3:** spawn só `clippia scraper tick` / `--dry-run` (args fixos, força
  bruta de `Command::new("clippia")`); leituras só dos caminhos
  resolvidos de `settings/*.yaml` (`index.yaml`, `runs/*.json`,
  `runs/.tick.lock`, `<id>/.clippia/scraper/atual.json`, `<id>/capa.*`,
  `settings/scraper.yaml`). Comandos Tauri: `ler_estado`,
  `run_tick_dry_run`, `run_tick`. **Não** existe comando de
  `credentials check` porque a allowlist F3 não o inclui — a pill usa
  os sinais locais acima; endurecer a detecção é F5. Novo dep
  `serde_yaml 0.9`.
- **Dívidas F3 do spike, corrigidas:** (a) CSP restritiva em
  `tauri.conf.json` (sem `null`): `default-src 'self'`, scripts só
  `'self'`, `img-src 'self' data:` (capas), connect só ipc/localhost
  dev, `frame-ancestors 'none'`; (b) raiz hardcoded removida —
  `roots.prateleira`/`roots.saida` de `settings/paths.yaml` como o
  backend (fallback top-level e, só na ausência total da chave, o
  default `data/campaigns` do backend — não é a fonte da verdade;
  raiz do repo via `CARGO_MANIFEST_DIR`, dev local v1); (c) caixas de
  fixture removidas (`desktop/fixtures/` apagada; tela lê a prateleira
  real, ausente = empty state). Títulos "F0 spike" removidos.

### Testes (execution real)

- `npm run build --prefix desktop` → **OK** (vite 1.21s; elapsed total
  6,8s; js 157,84 kB gzip 50,65 kB).
- `cargo build --manifest-path desktop/src-tauri/Cargo.toml` → **OK**
  (38,9s; binário 13.413.376 bytes).
- `cargo test` → **10 testes OK** (paths relativo/top-level/default,
  chips do YAML, ISO/stale, lock simétrico, id/traversal, base64/sniff,
  agrupado só por sinal real, parse do índice, capa em tmp).
- Binário aberto 6s: `hasExited=False`, title "Clippia Studio",
  `responding=True`; fechou limpo. **Sem clique automatizado, sem tick
  real** (só `clippia --compact scraper tick --dry-run` via CLI:
  `dry_run`, `browser_indisponivel`, contadores zerados; `data/campaigns/`
  continua **ausente** — zero escrita).
- Suíte scraper intocada: `test_scraper_*.py` → **323 testes OK**
  (exit 1 do PowerShell é o artefato de stderr já registrado, não falha).
- Auditoria por grep: 0 `password` e 0 comandos proibidos em
  `desktop/src/`; invokes da UI = só `ler_estado`/`run_tick_dry_run`/
  `run_tick` (3, App.tsx:168/204/213); único `Command::new` do Rust é
  `clippia scraper tick [--dry-run]`.

### Checklist G3 (honesto — NÃO declara G3 PASSA)

| Item | Status | Evidência/pendência |
|---|---|---|
| G3.0 gate humano visual | **PENDENTE** | aprovação do usuário sobre a tela rodando |
| G3.1 estreia vazia honesta | PARCIAL | código + binário abre sem crash; prateleira real ausente exercita o caminho, mas a conferência visual é do G3.0 |
| G3.2 lista fiel / agrupado / stale | PARCIAL | lógica coberta pelos testes Rust (stale, agrupado, índice); conferência visual com fixture real é do G3.0/G1.2 |
| G3.3 chips do YAML | PARCIAL | teste Rust muda os valores no texto e o chip muda (`chips_vem_do_yaml_nao_hardcoded`); reabrir conferindo visual = G3.0 |
| G3.4 dry-run zero escrita + confirmação | PARCIAL | dry-run via CLI zero escrita (prateleira ausente); fluxo modal pela UI não clicado nesta rodada — fica p/ o smoke G1.2/G3.0 |
| G3.5 shell confere PRD | PARCIAL | 264px recolhível, tokens, tema persistido, H1 por horário no código; amostragem visual = G3.0 |
| G3.6 nenhuma senha | PASSA (grep) | 0 `password` no fonte da UI |
| G3.7 sem spawn na abertura | PASSA (código) | abertura chama só `ler_estado` (leitura + sonda TCP loopback, sem spawn) |

### Débitos p/ F4/F5

- F4: ligar `decide` (Approve/Reject), drawer Brief, comandos Rust de
  abrir pasta/YAML no Explorer (hoje botões inertes, nenhum comando).
- F5: endurecer a pill (sinal de vault real p/ além dos runs; CDP
  respondendo ≠ sessão logada — hoje o rótulo segue o PRD RF6).
- Smoke real do Refresh (tick real pela UI) aguarda G1.0 (usuário);
  `graphify update .` rodado ao fim. Sem commit; `app/` Python,
  `bruto/`/`.llc`/`Cortes/`/`data/campaigns/` intocados.

## 2026-12-14 — Fix de build F3: release standalone embute o frontend (debug NÃO entrega a janela)

### Problema (confirmado com screenshot do usuário)

- O binário entregue antes (`desktop/src-tauri/target/debug/clippia-studio.exe`,
  de `cargo build` sem `--release`) **não serve p/ entregar**: no perfil
  dev o Tauri carrega `build.devUrl` (`http://localhost:1420`, Vite dev
  server) no WebView2; sem nenhum dev server rodando, a janela mostra a
  página de erro do Edge "localhost se recusou a se conectar /
  ERR_CONNECTION_REFUSED". As validações anteriores só provavam processo
  vivo/`Responding` — nunca o conteúdo renderizado.

### Fix executado (sem tocar fonte nem config)

- `@tauri-apps/cli` já estava em `devDependencies`
  (`desktop/package.json:18`, `^2`) e em `node_modules/.bin/tauri.cmd` —
  caminho `npx tauri build --no-bundle`; **nenhum** substituto silencioso
  (`cargo build --release` não foi preciso). **Zero** arquivos de fonte/
  config em `desktop/` alterados nesta rodada (`tauri.conf.json` já estava
  certo: `frontendDist: ../dist`, `beforeBuildCommand: npm run build`).
- Comando exato (de `desktop/`, cargo no PATH):

  ```powershell
  $env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
  npx tauri build --no-bundle
  ```

  Saída: `Running beforeBuildCommand npm run build` (vite 5.4.21, 33
  módulos, js 157,84 kB gzip 50,65 kB) → `Finished release profile
  [optimized] in 4m 26s` → `Built application at:
  ...\target\release\clippia-studio.exe`. Sem bundle: nenhum MSI/NSIS
  gerado (nem tentado — sem WiX/NSIS envolvidos).
- Por que embute: o CLI roda o `beforeBuildCommand` (`npm run build` →
  `desktop/dist/`) e compila o Rust em **perfil release**; nesse perfil o
  `tauri-build` embute `frontendDist` (`../dist`) no binário e o WebView2
  carrega os assets pelo protocolo customizado do Tauri — **sem** depender
  de `devUrl`. Já o `cargo build` debug (perfil dev) usa `devUrl`
  (`http://localhost:1420`) e sem Vite no ar vira o erro acima. Ou seja:
  o bug não era config, era **perfil de build errado p/ entrega**.
- Binário release: `desktop/src-tauri/target/release/clippia-studio.exe`
  — **9.093.632 bytes**, mtime **2026-12-14 16:48:32** (ignorado pelo git:
  `desktop/.gitignore:3 src-tauri/target/`).

### Prova de conteúdo renderizado (screenshot — não processo)

- Antes de lançar: `Get-NetTCPConnection -LocalPort 1420 -State Listen`
  → **nenhum listener** (`PORTA1420=LIVRE` — nenhum Vite dev server).
  O release carregou sem dev server ⇒ prova de standalone.
- Lançado o binário release (PID 77064, título "Clippia Studio",
  `Responding=True`); janela trazida p/ frente e capturada via
  `.NET`/`CopyFromScreen` do retângulo da janela (1116×789) →
  `C:\Users\mathe\AppData\Local\Temp\opencode\clippia-studio-release.png`
  (48.301 bytes, 2026-12-14 16:48:51), lida de volta com a tool `read`.
  **O que a screenshot mostra (legível, não é a página de erro):**
  sidebar "Clippia Studio" + botão "Discover campaigns", item ativo
  "Campaigns" com badge `0`, "Clips / Effects (futuro) / Settings",
  campanhas "ryan-serhant"/"sean-omalley"; main com H1 "Boa tarde",
  subtítulo "Revise as candidatas da prateleira de Content Rewards.",
  busca `podcast`, pill "Sem sessão", chips "CPM ≥ 100¢ · restante ≥ $500 ·
  progresso ≤ 90% · status: active", botão "Refresh now" e o empty state
  **"Nenhuma campanha na prateleira ainda"** ("A prateleira (ainda não
  existe neste repo) é criada pelo primeiro tick…") + botão "Run
  discovery dry-run".
- App fechado ao fim (`CloseMainWindow` → saiu limpo, exit 0).
- **Veredito honesto: conteúdo PROVADO** p/ a tela Campaigns vazia
  standalone (empty state real, sem Vite). O que continua pendente do
  clique do usuário é só o gate visual G3.0 (aprovação estética) e o
  exercício dos botões (Refresh/decide) — nenhum clique automatizado
  nesta rodada, sem tick real/clip/review, `tauri dev` **não** usado
  como prova.

### Comando ÚNICO daqui pra frente (entregar/abrir a janela)

```powershell
cd desktop; $env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"; npx tauri build --no-bundle
# abrir: desktop\src-tauri\target\release\clippia-studio.exe
```

> `cargo build` **sem** `--release` (debug) NÃO serve p/ entregar a
> janela: ele aponta p/ `devUrl`/`localhost:1420` e sem Vite mostra o
> erro do Edge. Debug só serve com `tauri dev` (que sobe o Vite) — nunca
> como prova/entrega standalone.

### Testes / escopo desta rodada

- `npm run build` (frontend, isolado) → **OK** (`tsc && vite build`,
  33 módulos, js 157,84 kB gzip 50,65 kB) — mesmo resultado do
  `beforeBuildCommand` dentro do `tauri build`.
- Suíte scraper **não** rerodada (zero Python tocado, por instrução).
- `git status --short --untracked-files=all -- desktop`: nenhuma fonte/
  config tocada por esta rodada (a pasta `desktop/` segue inteira
  untracked de rodadas anteriores, sem commit); artefatos gerados são
  ignorados e conferidos com `git check-ignore -v` (4/4: `dist/`,
  `node_modules/`, `src-tauri/target/`, `src-tauri/gen/`). Único arquivo
  editado: este `progresso.md`. `app/` Python intocado. Sem commit.

## 2026-12-14 — Redesign visual: port da cópia LaunchVFX pro binário (só TSX/CSS/fontes)

### Fonte e arquivos

- **DÉBITO DE ORIGEM (registrado, não bloqueou):** o arquivo
  `launchvfx-studio-copy.html` **existe e foi verificado pelo orquestrador**
  em `C:\Users\mathe\Videos\clipping\launchvfx-studio-copy.html` (17.403 B);
  o ambiente de subagente desta rodada não o enxergou (glob `**/*launchvfx*`
  = 0) e a conferência literal veio depois, na F4, pelos valores colados
  pelo orquestrador da leitura direta do arquivo. O port desta rodada foi
  reconstruído das screenshots + descrição do orquestrador (tokens,
  `.red-plate`, `.composer`, `--r-card`/`--shadow-pop`, card Credits,
  sidebar 264px, ícones) — hoje os SVGs são equivalentes desenhados à mão.
- **Alterados:** `desktop/src/App.tsx` (só apresentação: ícones SVG inline,
  hero, composer, card de status, avatar PL), `desktop/src/App.css`
  (reescrito), `desktop/src/assets/fonts/inter-var.woff2` +
  `inter-tight-var.woff2` (novos, latin variáveis do Google Fonts, baixados
  nesta sessão) e este `progresso.md`. **Rust/`tauri.conf.json` intocados**
  (CSP já era `font-src 'self' data:` — nenhuma chamada nova ao backend).
- Verificado por grep: invokes idênticos (`ler_estado`,
  `run_tick_dry_run`, `run_tick` — 3, sem arg novo); 0 URLs externas no
  TSX/CSS (sem link Google Fonts); polling 1,5s, guarda de tick, pill de
  4 estados, empty state literal RF8, modal dry-run→confirm, ações inertes
  e Promote disabled "F11 pendente" intactos. `app/` com zero edição desta
  rodada (modificações pré-existentes alheias, incl.
  `app/core/settings.py`, intocadas). Sem tick real/Edge real/clip/review,
  sem commit. `cargo test` não rodado (zero Rust tocado) e suíte scraper
  não rerodada (zero Python), conforme instrução.

### O que foi portado vs adaptado

| Da cópia | Como entrou |
|---|---|
| Tokens dark, sidebar 264px, nav com ícones + pill de badge | Portado (badge = candidatas, conteúdo nosso) |
| Botão vermelho gradiente/glow (`.red-plate`) | Portado em Discover/Refresh/dry-run/modal |
| Hero Inter Tight grande + subtítulo | Portado com textos da Campaigns do PRD (saudação + "Revise as candidatas…") |
| Painel `.composer` raised/radius/sombra | Portado abrigando busca+chips+Refresh (conteúdo RF5/RF7) |
| Card Credits (topo label/valor, barrinha, rodapé 2 colunas) | Adaptado: status honesto da prateleira/sessão/último tick, barra = candidatas/total — nada de "Credits/10/10" |
| User-row avatar+nome/e-mail | Adaptado: avatar "PL" + "Perfil local/mascarado" como hoje (nada de nome/e-mail da cópia) |
| Projects/Edit history/composer texts | Adaptado: rótulos nossos CAMPAIGNS/TICK HISTORY; nenhum texto do composer copiado |
| Inter Tight + Inter (Google Fonts) | Adaptado p/ empacotamento local woff2 + `@font-face`; CSP restritiva mantida |

### Build/prova (comando único do fix release acima)

```powershell
cd desktop; $env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"; npx tauri build --no-bundle
```

- `npm run build` → **OK** (tsc + vite; woff2 embutidos no `dist`,
  js 160,75 kB gzip 51,68 kB). Release: `Finished release profile in
  58.83s` → `desktop/src-tauri/target/release/clippia-studio.exe`.
- Porta 1420 **LIVRE** antes/depois (nenhum listener) ⇒ standalone provado;
  nenhum `clippia-studio.exe` rodando antes do relink.
- **Screenshot do release:**
  `C:\Users\mathe\AppData\Local\Temp\opencode\clippia-studio-design.png`
  (104.625 bytes, via PrintWindow da janela do release, lida de volta).
  Mostra a tela Campaigns no visual novo — sidebar com ícones/badge pill,
  CTA vermelho gradiente c/ glow, card de status estilo Credits, perfil PL,
  hero "Boa noite" Inter Tight grande, composer com busca `podcast`+chips
  RF20+Refresh vermelho, pill "Sem sessão" e empty state RF8 literal
  ("Nenhuma campanha na prateleira ainda" + "Run discovery dry-run").
  **Não** é página de erro/`ERR_CONNECTION_REFUSED`. App fechado limpo
  (exit 0) ao fim. Primeira captura via `CopyFromScreen` pegou a janela do
  Edge na frente (descartada; refeita com PrintWindow).

### Débitos restantes

- `launchvfx-studio-copy.html` existe (verificado pelo orquestrador,
  17.403 B, `C:\Users\mathe\Videos\clipping\launchvfx-studio-copy.html`);
  a conferência literal dos tokens foi feita na F4 pelos valores colados
  pelo orquestrador — paths de ícone exatos seguem equivalentes à mão.
- Fontes: empacotadas local (Inter/Inter Tight variáveis latin 400–700
  via peso variável) — sem débito de rede; conferir peso 600/700 visual no
  gate humano.
- **G3.0 visual do usuário REABERTO p/ este visual** (aprovação estética
  pendente; nenhum clique automatizado, Refresh/decide não exercidos).
- Tema claro existe (`data-tema=light` + `localStorage`) mas a prova por
  screenshot foi só do dark default.

## 2026-12-14 — F4 ligações: Approve/Reject, Brief drawer, Open folder (IMPLEMENTADOR)

### Feito (só `desktop/` + este registro; zero Python tocado)

- **Approve/Reject reais (RF9):** comandos Rust novos `aprovar_campanha` /
  `rejeitar_campanha` (dois comandos; a UI manda só `externalId`, verbo é enum
  interno no Rust — nunca texto livre). Args montados só no Rust:
  `clippia scraper decide <id> aprovar|rejeitar` via `montar_args_decide`
  (id pela mesma regex de `shelf._ID_SEGURO`; inválido/traversal recusado
  ANTES de montar `Command`), sem `--destino`, sem shell. Guarda
  `DECIDE_EM_EXECUCAO` (swap atômico, espelho de `tick_em_execucao`):
  segundo clique em voo → `decide_em_execucao` nomeado, zero spawn — cumpre
  a condição "UI serializa até adquirir o lock de verdade" do risco
  check-then-write da F2; o backend segue só consultando o cadeado do tick.
  Exit ≠ 0 vira erro preservando o código nomeado do backend
  (`tick_em_execucao`, `pasta_inexistente`, `destino_invalido`, `falha_io`…)
  mapeado na UI p/ texto + próxima ação (nunca traceback/segredo). Approve é
  direto; **Reject pede confirmação em modal com o nome da campanha**.
  Sucesso → relê `ler_estado` e o selo vem do `decisao.yaml` relido:
  ajuste mínimo no enriquecimento — `decisao_do_arquivo` sobrepõe `decision`
  quando o arquivo da pasta existe e é válido (índice velho não vence);
  ilegível/inválido = warning nomeado + valor do índice. Repetir a mesma
  decisão = no-op visível (backend idempotente, selo estável).
- **Brief drawer (RF10):** `ler_brief` allowlistado (id validado, caminho sob
  `<prateleira>/<id>/brief.txt`, teto 256KB com `brief_truncado` nomeado;
  ausente/vazio → `brief_ausente` nomeado, nunca branco). Pré-join segue o
  marcador do backend: `atual.json.locked.materials > 0` → linha
  "bloqueado até entrar" no drawer (sem campo inventado). Drawer lateral
  (`shadow-pop`, overlay) fecha com X/Esc/clique no overlay.
- **Open folder (RF11):** `abrir_pasta_campanha` / `abrir_pasta_prateleira`
  via `explorer.exe` com o caminho resolvido no Rust (a UI nunca manda
  caminho); falha de spawn/explorer = `explorer_falhou` nomeado.
- **Promote inalterado:** desabilitado, tooltip "F11 pendente", sem invoke.
- **Fix truncamento (revisão do redesign):** TICK HISTORY com
  `.run-status{min-width:0;ellipsis}` + `title` completo e contadores
  `flex:none`; card "Último tick" com wrap (`overflow-wrap:anywhere` só como
  último recurso) sem estourar a sidebar.
- **Alinhamento literal à cópia:** tokens `:root` dark/light conferidos
  contra os valores literais colados pelo orquestrador (arquivo
  `launchvfx-studio-copy.html`, 17.403 B, verificado pelo orquestrador —
  ambiente de subagente não o enxergou): `--r-card` 14px→18px,
  `--line`/`--line-strong` rgba literais, `--red-plate`/`--red-glow`,
  `--side:264px` no lugar do 264px hardcoded, light alinhado literal.
  Sem redesenho de layout nem troca de conteúdo.

### Testes (execução real)

- `cargo test` → **16 testes OK** (10 anteriores + 6 novos: args do decide
  sem `--destino`; id inválido/traversal recusado sem spawn; guarda
  segundo-em-voo; caminho nunca fora da prateleira; `ler_brief`
  presente/ausente/grande/traversal + bloqueado; overlay
  aprovar→selo muda / repetir→estável em tmp, sem tocar a prateleira real).
- `npm run build` → **OK** (vite 1,57s; js 165,87 kB gzip 52,91 kB).
- Suíte scraper (`test_scraper_*.py`) → **323 testes OK** (zero regressão;
  nenhum arquivo Python tocado por esta rodada).
- Release SOMENTE via `npx tauri build --no-bundle` (único comando;
  `clippia-studio.exe` nenhum rodando antes do link; porta 1420 livre) →
  `target/release/clippia-studio.exe`. Screenshot
  `Temp\opencode\clippia-studio-f4.png` (98.855 B, PrintWindow, lida de
  volta): tela no visual aprovado, TICK HISTORY `17:34 skipped_browser_u…`
  com ellipsis + contadores `+0 ↻0`, card "Último tick" quebrado dentro da
  sidebar. **Drawer/Approve não exercitados por clique** (sem dados reais
  de campanha nesta sessão — prateleira com `index.yaml` vazio; nenhum
  clique automatizado).
- Auditoria de spawns (RF17): invokes da UI = `ler_estado`,
  `run_tick_dry_run`, `run_tick`, `aprovar_campanha`, `rejeitar_campanha`,
  `ler_brief`, `abrir_pasta_campanha`, `abrir_pasta_prateleira`;
  `Command::new` finais = só `clippia` (tick/decide) e `explorer.exe`.
  Nenhum `promote`/`clip*`/`render`/`post-send`/`gatilhos-*`; Promote sem invoke.

### Checklist G4 honesto

| Item | Status | Evidência/pendência |
|---|---|---|
| G4.1 Approve/Reject reais | PARCIAL | Ligação + overlay provados por teste Rust em tmp; clique real pela UI não exercitado (sem campanha na prateleira nesta sessão) |
| G4.2 Idempotência via UI | PARCIAL | Backend idempotente já provado na F2 (suíte 323 OK) + overlay estável no teste; 2 cliques reais pela UI pendentes do smoke com dados |
| G4.3 Brief honesto | PARCIAL | `bloqueado até entrar` via `locked.materials` e `brief_ausente` nomeado provados no teste Rust; drawer visual não aberto por clique |
| G4.4 Open folder certo | PARCIAL | Resolução de caminho provada em teste (nunca fora da prateleira); clique no Explorer não executado (evitaria clique automatizado) |
| G4.5 Promote inertíssimo | PASSA (código/auditoria) | `disabled` + tooltip "F11 pendente"; nenhum invoke/`Command` de promote no fonte |
| G4.6 Auditoria (GG6) | PASSA | Só `scraper tick`/`scraper decide`/`explorer.exe` nos spawns finais |

### Observação sobre `data/campaigns/`

- Diferente do registrado nas rodadas anteriores, `data/campaigns/` **existe
  agora** (`index.yaml` + `runs/20261214T173456-*.json`, ambos 17:34:56, do
  run `skipped_browser_unavailable` visível na screenshot) — criado fora
  desta rodada F4 (nenhum tick/decide real rodado aqui; testes só em tmp).
  Não foi apagado nem alterado: apagá-lo seria escrita fora do escopo.

### Débitos p/ F5

- Pill endurecida (sinal de vault real/CDP≠sessão logada), warnings/stale
  além do já feito, `skipped_locked` destacado — fora do escopo F4.
- Engrenagem de chips (abrir `settings/scraper.yaml`) segue inerte sem
  comando novo; decidir na F5 se entra como leitura/Explorer allowlistado.
- Smoke manual do ciclo aprovar→reler→selo e do drawer com campanha real
  aguarda dados na prateleira (pós-G1.0/G1.2).

### Fix pós-revisão F4 (rodada corretiva)

- `abrir_pasta_*`: `is_dir()` no caminho resolvido antes do spawn; pasta
  inexistente/arquivo → `pasta_inexistente` com zero `explorer.exe` (função
  `abrir_pasta_com` + launcher injetável); vetores `id_valido` unicode/>200 e
  `decisao.yaml` sintaxe inválida (`None` + `decisao_ilegivel`).
- `cargo test` → 19 OK (16+3); `npm run build` OK. Sem `tauri build` nesta rodada.
- Revisor-2 da F4: APROVA (must-fix resolvido; contagens reproduzidas). Rebuild do
  release pelo orquestrador em 2026-12-14: `npx tauri build --no-bundle` EXIT=0,
  `clippia-studio.exe` 9.282.560 B (20:37) já contém o fix. **F4 fechada** —
  pendente só o clique real pós-smoke (G1.0/G1.2) p/ aprovar de verdade na UI.

## 2026-12-14 — F5 hardening final (stale/warnings/lock/sessão) (IMPLEMENTADOR)

### Feito (só `desktop/` + este registro; zero Python tocado)

- **Pill endurecida (RF6, fecha Q2):** decisão fatorada em função pura Rust
  `decidir_pill(SinaisPill)` com prioridade documentada no código:
  tick/lock fresco (sessão) > vault travado > CDP > sem sessão. Sinal REAL de
  vault novo: spawn allowlistado `clippia scraper credentials check --service
  contentrewards` (args fixos no Rust, timeout 5s), cache 30s em memória —
  `ler_estado` é sob demanda (abertura + polling só em tick), sem spawn a cada
  poll de 1,5s. Só o código mascarado final volta (`ok`/`vault_locked`/
  `nao_configurado`/… — `codigo_do_credentials_check`, sufixo do item nunca
  chega à UI); `ok`/`vault_locked` decidem, o resto cai p/ a inferência antiga
  dos runs, rotulada "(inferido dos runs…)" na UI. Backend já emitia esses
  códigos (`cmd_credentials_check`, mascara item) — **nenhum código Python
  novo/alterado**. Rótulo honesto: "Edge pareado (CDP)" + detalhe visível
  "CDP 127.0.0.1:9222 respondeu — sessão logada não garantida"; handoffs
  visíveis sob a pill ("abrir o Edge pareado"/"destravar o Bitwarden"), nunca
  senha na UI. Sonda CDP loopback mantida (300ms).
- **Config tipo-errado não vira default silencioso:** `config_de_scraper`
  agora devolve `(cfg, avisos)` espelhando o parse estrito do Python
  (`app/scraper/config.py`): seção/campo presente com tipo incompatível ou
  fora da faixa → warning nomeado `config_tipo_invalido:<campo>` (banner
  visível de avisos de leitura + chips mostram o que deu p/ ler); campo
  ausente/`null` segue default sem warning; YAML sintaticamente inválido
  continua erro nomeado `yaml_invalido`. Raiz não-mapa e `schema` divergente
  também surface.
- **Runs corrompidos nomeados:** `ler_runs` devolve `(runs, n_ilegíveis)`;
  ilegível não derruba a lista e vira warning agregado
  (`runs_ilegíveis:<n>` em `read_warnings` + contador `runs_ilegiveis` com
  linha discreta "⚠ N run(s) ilegível(eis)" na TICK HISTORY). `atual.json`
  ilegível já tinha warning por campanha (`atual_ilegivel:<id>`); ausente é
  estado normal pré-coleta, sem warning novo.
- **Warnings verbatim (RF14/E7):** campanha = um `<p>` por warning, `title`
  com o texto completo (`\n`); run = `title` com warnings (um por linha) +
  status; `read_warnings` em banner próprio. `stale` agora é ⚠ + texto
  ("⚠ stale · há Xh") com idade vs `stale_after_hours` no `title` — não só cor.
- **Junction/symlink (barato, escopo `ler_brief`):** `caminho_sob_a_raiz`
  canonicaliza raiz/alvo e exige prefixo sob a prateleira canônica (fail-closed);
  pasta ou `brief.txt` junction p/ fora = `caminho_fora_da_prateleira` nomeado,
  conteúdo NÃO servido. Resto da ponte segue com o débito registrado abaixo.
- **Banner `decisao_ilegivel` (+ `decisao_status_invalido`):** texto+próxima
  ação próprios em `acaoPorErro` (antes caía no genérico com o código cru).

### Testes (execução real)

- `cargo test` → **24 testes OK** (19 + 5 novos: todas as combinações de
  prioridade da pill; parse do credentials check só-código-mascarado — sufixo
  do item não volta; config tipo-errado → warning nomeado e ausente sem
  warning; run corrompido → agregado sem derrubar a lista; junction fora da
  raiz recusada em tmp via `mklink /J` real). Testes só em tmp — `data/campaigns/`
  real intocada (índice vazio + run 17:34 preservados, sem tick nela).
- `npm run build` → **OK** (vite 1,15s; js 167,34 kB gzip 53,27 kB).
- Suíte scraper `test_scraper_*.py` → **323 testes OK** (confirmação de zero
  toque em Python: nenhum arquivo de `app/` editado nesta rodada).
- Release SOMENTE via `npx tauri build --no-bundle`: o `clippia-studio.exe`
  aberto pelo orquestrador (PID 72916) foi **morto antes do link** e o link
  rodou livre. Screenshot `Temp\opencode\clippia-studio-f5.png` (100.282 B,
  PrintWindow, lida de volta): tela principal com pill **"Sem sessão"** +
  handoff visível "abrir o Edge pareado" (sinais reais do momento: CDP fora,
  credentials `nao_configurado`, runs sem `vault_locked`), TICK HISTORY
  `17:34 skipped_browser_u…`, empty state RF8. Sem clique automatizado, sem
  tick real, sem Edge real. App fechado limpo ao fim.
- **RF18/GG5:** grep no fonte da UI (`password|cookie|totp|senha`,
  case-insensitive) = **0**; `type="password"` = 0. Auditoria de spawns:
  `Command::new` de produção = só `clippia` (tick/decide/credentials check,
  args fixos) e `explorer.exe` (`cmd` só dentro de `#[cfg(test)]`); 0
  `clip-review`/`gatilhos-approve`/`promote` (GG6). Nota: a abertura agora
  spawna 1× o `credentials check` (allowlist F5, cache 30s) — o "0 spawn na
  abertura" do G3.7 original vale p/ a F3; sob demanda via `ler_estado`.

### Checklist G5 honesto

| Item | Status | Evidência/pendência |
|---|---|---|
| G5.1 Lock vira estado | PARCIAL | `skipped_locked` nomeado+ação já existia (F3/F4); pill tem prioridade 1 p/ lock fresco (teste puro) — fixture visual com lock fresco pela UI não exercitada (sem clique) |
| G5.2 Warnings visíveis | PASSA (código/teste) | verbatim por linha/run/banner + teste de run-ilegível; conferência visual com fixture real = gate humano |
| G5.3 Pill nos 4 estados | PARCIAL | função pura testada em todas as combinações + sinal real de vault; 4 cenários vivos (Edge/Bitwarden/tick reais) são do usuário (sem Edge/tick real nesta rodada) |
| G5.4 Sem retry cego | PASSA (código) | nenhum retry novo; sonda CDP 300ms, credentials com timeout 5s e cache — nada em loop |
| G5.5 Limpeza final (GG1–GG6) | PARCIAL | GG5/GG6 PASSA acima; GG1 (suíte completa) não rerodada por escopo (só scraper 323 OK, zero Python); GG3 no retorno |

### Continua pendente (gates do usuário, sem mudança nesta rodada)

- Visual G3.0 sobre o build final; clique Refresh dry-run pela UI; smoke
  G1.0/G1.2 (Edge pareado real); clique aprovar real pós-coleta (G4.1 vivo).
- Débito junction além do `ler_brief`: capa/decisão/`atual.json` seguem com a
  checagem lexical atual (`id_valido` + pai == prateleira) — canonicalizar o
  resto da ponte é débito explícito, não feito p/ não reescrevê-la.
- Engrenagem de chips (abrir `settings/scraper.yaml`) segue inerte (débito F4).
- `data/campaigns/` real não escrita/apagada; `app/core/settings.py` (conflito
  alheio) intocado. `graphify update .` ao fim; sem commit.

## 2026-12-14 — F5 polish final: ressalvas R1–R4 do Revisor (IMPLEMENTADOR)

Escopo fechado nos 4 itens não-bloqueantes; só `desktop/` + este registro
(zero Python tocado nesta rodada). Campos `browser.*`/`max_*_per_run`
surfaceando na UI = débito R3-parcial registrado, NÃO implementado.

- **R1 — credentials check: último token conhecido vence.**
  `codigo_do_credentials_check` agora varre `split_whitespace().rev()` e
  devolve o ÚLTIMO código conhecido — alinhando código e o comentário
  "código final/mascarado". Teste novo: `vault_locked` no meio + `ok` depois
  → `ok`; vice-versa → `vault_locked`; sufixo `item=****a1b2` nunca volta
  (assert sem `****`/`a1b2`/`item=` — só o enum sai da função).
- **R2 — vault inconclusivo rotulado na pill (sem novo estado).** Helper
  puro Rust `vault_nao_verificado(real, pill)` + campo `vault_nao_verificado`
  no `Estado`: real `None` + pill `pareado_cdp`/`sem_sessao` → rótulo ganha
  sufixo "(vault não verificado)" e o handoff cita o vault. Teste puro das
  combinações (real decide → sem sufixo; tick/`vault_travado` → sem sufixo).
- **R3 — `searches` string-simples não é aceita.** Parse de
  `discover.searches` alinhado ao Python (`config.py` `_searches`): item
  string ou sem `term` texto não-vazio → warning
  `config_tipo_invalido:discover.searches`, varredura completa (inválido
  depois do válido também surface) e termo da UI só de item válido (sem
  inválido, fica o default `podcast`). Teste novo com searches string +
  mista (string/`term` válido/sem_term).
- **R4 — contagem de runs ilegíveis completa.** `ler_runs` varre TODOS os
  `runs/*.json` parseando/contando ilegíveis (sem o `break` aos 5 válidos),
  devolvendo só os 5 válidos mais recentes na mesma ordenação. Teste novo:
  tmp com 6 válidos + corrompido mais antigo → 5 runs, agregado conta 1.

### Validação (execução real)

- `cargo test` → **28 testes OK** (24 + 4 novos, um por item); tmp apenas,
  `data/campaigns/` real intocada. `npm run build` → **OK** (vite 1,20s;
  js 167,69 kB gzip 53,33 kB).
- Zero toque em Python confirmado: `test_scraper_decide` +
  `test_scraper_tick` → **48 passed** (+2 subtests).
- **Rebuild release obrigatório:** nenhum `clippia-studio.exe` rodando antes
  do link; comando único `npx tauri build --no-bundle` de `desktop/` (cargo
  no PATH via `~/.cargo/bin`). Binário novo:
  `desktop/src-tauri/target/release/clippia-studio.exe` — **9.271.808 B,
  mtime 2026-12-14 20:52:45**.
- Screenshot do release `Temp\opencode\clippia-studio-f5-polish.png`
  (**101.927 B**, PrintWindow, lida de volta): tela principal com a pill
  **"Sem sessão (vault não verificado)"** + handoff "abrir o Edge pareado —
  vault não verificado" no estado real (credentials inconclusivo, CDP fora;
  sem forçar estado com tick/Edge reais). App fechado limpo ao fim.
- `graphify update .` ao fim; sem commit, sem tick/decide/Edge reais.
- **Revisor-2 do polish: APROVA (F5 fecha)** — R1/R2/R3/R4 conferidos com probes
  próprias (28 cargo / 48 decide+tick reproduzidos; binário 20:52:45 confere).
  **Código F0–F5 fechado.** Pendente só de gate manual do usuário: smoke live
  G1.0/G1.2 (Edge pareado logado → dry-run com hash → tick real) e o primeiro
  clique real de aprovar na UI; débito não-bloqueante R3-parcial (`browser.*`/
  `max_*_per_run` sem surface na UI) registrado.
- **Smoke live + bugfix `payload_ausente` (2026-12-15, pós-F5):** causa era a
  fonte, não o timing — detalhe vem de `GET /api/campaign/campaigns/{id}`
  (poll no HTML refutado com `anchors_queryKey=0`); fix API→embedded + guarda
  cfg/metrics + fetcher HTTP (`OpenerDirector.open`) aprovados em 2 revisões
  (suíte scraper 379 OK). Tick real: **21 candidatas** na prateleira, todas com
  CPM (100–300¢) e capa, 11 com `brief.txt`, 0 falhas de coleta; 5 cards
  adiados pelo teto de 10 novas/run. Detalhe completo em
  `docs/prds/scraper-campanhas/progresso.md`. Pendente só do usuário: abrir o
  Brief e clicar **Approve campaign** real na UI.

## 2026-12-15 — Smoke live G1.0/G1.2/G1.3: BLOCKER no passo 1 (CDP fora) — SEM dry-run/tick

Executor do smoke (pré-condição do orquestrador/usuário: Edge pareado aberto
com CDP respondendo e login manual confirmado). Parou no primeiro sinal,
conforme o runbook — **nenhum** `clippia scraper tick` (nem `--dry-run`)
rodado nesta tentativa; nada sobe outro perfil.

### Comandos + saídas resumidas

1. **Sanidade CDP (passo 1) — FALHOU:** `GET http://127.0.0.1:9222/json/version`
   via `Invoke-RestMethod` e 3×
   `curl.exe --noproxy "*" http://127.0.0.1:9222/json/version` (01:05:03,
   01:05:11, 01:05:20) → todas `curl: (7) Failed to connect … Could not
   connect to server`, exit 7. `Test-NetConnection 127.0.0.1:9222` →
   `TcpTestSucceeded=False`; `Get-NetTCPConnection -LocalPort 9222 -State
   Listen` → nenhum listener; nenhum `msedge.exe` com
   `--remote-debugging` na linha de comando (só o Edge normal do usuário,
   intocado). `.clippia/edge-pareado` existe (mtime 2026-12-15 01:03:47;
   **não lido** — nada de cookies/Local State/histórico).
2. **Hash antes (só leitura):** função `Hash-Arvore` do runbook sobre
   `data/campaigns/` (raiz de `settings/paths.yaml` `roots.prateleira`).
   Pastas de campanha antes: **0** (só `runs/` + `index.yaml` com
   `campanhas: []`, 92 B, 2026-12-14 17:34:56). Arquivo a arquivo:
   `\index.yaml` `57E9CA52…DDF50FB` (92 B); `\runs\20261214T173456-d921ed72.json`
   `137A5D65…AF24FF7` (774 B, status `skipped_browser_unavailable`);
   `\runs\20261214T205425-de4d5abb.json` `8230E1F5…3355D3` (775 B, status
   `skipped_browser_unavailable`). Agregado (SHA-256 do texto da função):
   `2122E55B…662A7`.
3. **Dry-run / tick real: NÃO executados** (critério de parada do passo 1).
   Sem contadores, sem código nomeado novo de campo, sem pasta criada.

### Hash depois + diff

- Reaplicada a mesma função às 01:05:27: os 3 hashes por arquivo e o
  agregado `2122E55B…662A7` **byte-idênticos** ao antes — diff vazio
  (nenhum log de run novo, índice intocado). Isto prova só que *esta*
  tentativa não escreveu; **não** é a prova G1.3 do dry-run (que não rodou).

### Disposition honesta

- **G1.0 NÃO CONFIRMADO nesta sessão:** o orquestrador registrou Edge
  pareado aberto + login manual ("Pronto"), mas na sondagem do executor o
  CDP estava fora (provável janela pareada fechada antes do smoke).
  Requer reabrir o Edge pareado na 9222, logar de novo e repetir do passo 1.
- **G1.1 NÃO PROVADO nesta tentativa:** sem tick rodado (parada no passo 1
  por instrução); os 2 runs pré-existentes de 2026-12-14 já eram
  `skipped_browser_unavailable`, mas não são evidência desta rodada.
- **G1.2 NÃO PROVADO / BLOQUEADO:** nenhum tick real, 0 pastas criadas,
  `index.yaml` segue `campanhas: []`.
- **G1.3 NÃO PROVADO (dry-run não rodou):** hash antes/depois idênticos
  apenas entre sondagens somente-leitura do executor.
- G1.4/G1.5 sem mudança nesta rodada (nenhum adaptador/log de tick novo;
  perfil do Edge não lido, segredo nenhum impresso).

### Pendência / próximo passo exato

- Orquestrador/usuário: reabrir o Edge pareado
  (`msedge.exe --remote-debugging-port=9222 --user-data-dir=…\.clippia\edge-pareado https://contentrewards.com/c/discover`),
  confirmar `GET /json/version` respondendo + login, e reexecutar o smoke
  do passo 1. Sem commit; nada apagado de `data/campaigns/`.

- **Retomada 2026-12-15 01:46 (smoke):** CDP OK de novo e dry-run live rodou 1× (`descobertas=32 falhas=20 detalhes=20`, sucesso de detalhe 0/20, 19× `payload_ausente` c/ `anchors_queryKey=0` — hipótese do poll refutada, detalhe em `scraper-campanhas/progresso.md` §bugfix `payload_ausente`); **G1.3 PASSA** no dry-run (hash da árvore idêntico antes/depois, zero escrita); tick real não rodado pelo gate de rendimento ⇒ **G1.2 segue não provado** (discover 32, detalhe 0%).

## 2026-12-15 — Bugfix `payload_ausente` (pós-smoke real) + BLOCKER live no CDP

### Fato (smoke real de 2026-12-15T011658 — run log lido, não presumido)

- `data/campaigns/runs/20261215T011658-84a1fe5e.json`: `discovered=32`,
  `detail_fetches=20`, `coleta_falhou=19` (todas
  `coleta_falhou:<id>:payload_ausente`), `created=1`
  (`85899e19-…`, "$$10M PEPTIDE COMPANY!(Street Interviews + Podcast)"),
  `cpm_abaixo_piso=4`, `orcamento_restante_baixo=7`,
  `teto_detalhe_excedido=1`. Rendimento: **1/32**.
- Snapshot da única criada: `campaigns/detail=0`,
  `campaigns/discover-card=1` (sucesso via fallback), `payout=[]`,
  warnings `detail_missing,…,payout_ausente`. Todos os 20 passaram
  `wait_for_text(("Orçamento","Budget"))`.

### Causa

- **`payload_ausente` (provável, NÃO confirmada live nesta rodada):** o
  texto renderiza antes de o payload RSC entrar no HTML; a coleta lia
  `html()` uma única vez logo após o `wait_for_text` e declarava ausência.
  Consistente com o smoke (20/20 no texto, 1/20 com payload já presente
  na 1ª leitura), mas a confirmação exige o dry-run live do passo 6 —
  bloqueado abaixo. Se o dry-run não melhorar, a hipótese está refutada
  com dados e a próxima rodada olha o diagnóstico novo por card.
- **CPM null no índice (CONFIRMADA nos dados):** o filtro usou o CPM
  explícito do card via `CollectResult` (só em `campanha.yaml` na
  escrita), mas `atual.json` não tinha esse campo; `ler_pastas` relê do
  canônico e deriva do payout — vazio no fallback discover-card → null.
  Evidência: pasta criada com `payout_count=0`, `cpm_max_rate_cents: null`
  em `campanha.yaml` (regenerado pela manutenção dos runs seguintes) e
  `cpm_max_cents: null` no `index.yaml`.

### Fix (arquivos)

1. **Poll do payload** (`app/scraper/sources/contentrewards.py`): após o
   `wait_for_text` (que segue decidindo sessão/bot-check via probe,
   antes do poll), reextrai `html()` a cada 350ms até `Mapping` em
   `campaigns/detail` OU `campaigns/discover-card`, deadline total =
   o mesmo `timeout` do navigate/wait do fluxo (30s default, nenhum
   número novo), via `time.monotonic` injetável. Estourou → uma única
   `payload_ausente` nomeada, zero escrita (atual bom preservado).
2. **Diagnóstico sem vazar conteúdo** (`parse/embedded.py` +
   `sources/contentrewards.py` + `tick.py`): `extract_queries_with_warnings`
   preserva os warnings do extrator que `extract_queries` descartava;
   `diagnostico_extracao` resume só nomes/contagens (âncoras
   `"queryKey"`, allowlist presente, contagens detail/discover-card,
   warnings únicos). Vai na mensagem da exceção, em `exc.diagnostic`
   e no warning do tick como sufixo `|…` após o código —
   `tick._codigo` segue lendo só `exc.code`, `payload_ausente` estável
   no run log, nenhum código novo por card. Sem HTML cru/URL com query.
3. **Capa** (`app/scraper/shelf.py`): `capa_fetch_falhou:<Tipo>` agora
   inclui a mensagem saneada (query de URL e pares `k=v` removidos,
   texto simples, ~200 chars). Comportamento inalterado: pasta sem
   capa, próximo refresh tenta de novo.
4. **CPM null — ramo "campo único compatível" TOMADO:** campo aditivo
   opcional `Campaign.cpm_max_rate_cents` no `atual.json` (mesmo schema
   `campaign/1`, sem bump/migration: JSON antigo sem o campo lê `None`
   e cai na derivação atual do payout). `parse_campaign` grava o valor
   explícito, `projecao_campanha` o usa antes do payout — volta a fluir
   p/ `ler_pastas` → índice sem ler `campanha.yaml` de volta. Débito: a
   pasta já criada segue `null` até o próximo refresh OK reescrever o
   `atual.json` (a manutenção sozinha só regenera a projeção).

### Testes (fakes, sem rede)

- Novos em `test_scraper_collector.py` (5): payload só na 3ª captura →
  sucesso; nunca aparece → `payload_ausente` com diagnóstico
  (`anchors_queryKey=1`, `query_sem_data`, sem segredo) após deadline
  com relógio falso (700ms, 2 sleeps); fallback discover-card +
  CPM explícito persistido no `atual.json`/relido na projeção;
  diagnóstico no warning do tick sem trocar o código; capa com
  mensagem saneada. Existentes adaptados ao relógio injetável
  (`payload_ausente` preserva atual; sessão/bot nomeado ANTES do poll:
  probe único, zero sleep).
- Coletor: **13 testes OK**. Suíte scraper completa
  (`test_scraper_*.py`): **369 testes OK** (era 323 na F1; a suíte
  cresceu entre rodadas — contagem real desta execução). Exit 1 do
  PowerShell = artefato `NativeCommandError` já registrado, não falha.

### Validação live — BLOCKER (dry-run e tick NÃO executados)

- CDP fora na conferência pré-dry-run: `curl /json/version` exit 7 (2×) e
  `Test-NetConnection 127.0.0.1:9222` → `TcpTestSucceeded=False` (há
  `msedge.exe` do usuário, sem listener 9222 — janela pareada fechada
  depois do smoke; os runs 011938/012010 já eram
  `skipped_browser_unavailable`). Conforme a regra da rodada: parei,
  nada de subir perfil novo. **Gate não avaliável**: antes 1/20 →
  depois X/20 **desconhecido**; nenhum tick real; zero escrita em
  `data/campaigns/` nesta rodada (nenhum comando `tick` rodado).
- **Próximo passo exato (Edge pareado reaberto + logado):** hash da
  árvore (função do runbook) → `clippia --compact scraper tick --dry-run`
  com timeout folgado (pior caso do poll: ~30s/card em falha total) →
  contar `payload_ausente` vs sucessos no diagnóstico novo → só com
  melhora material, `clippia --compact scraper tick` 1× e conferir se
  as 19 falhas viram pastas e se o CPM da pasta existente sai do null.
- Disposition do rendimento 1/32: **mantido** (1 pasta criada, 19 falhas
  sem pasta) até a revalidação live acima. Sem commit;
  `app/core/settings.py` (conflito alheio) intocado; nada apagado em
  `data/campaigns/`. `graphify update .` rodado ao fim.

## 2026-12-15 — fonte real do detalhe (pós-refutação do poll)

- **Causa real:** `campaigns/detail` não é dehydrated no HTML (nem body nem
  documento integral — contagens idênticas nos ids falhos); detalhe parseável
  vem de `GET /api/campaign/campaigns/{id}` na sessão (`{data:{…}}`, shape
  atual do parser). Fix no collector: API → embedded (poll) →
  `payload_ausente` nomeado, com guarda de forma e diagnóstico
  `api_detalhe=<código>` (detalhe em `docs/prds/scraper-campanhas/progresso.md`,
  seção “Fonte real do detalhe”).
- **Revalidação:** dry-run 27,5s com falhas=0 e hash idêntico → tick real 1×:
  10 pastas novas + refresh da `85899e19…`, índice com CPM nas 11; sem brief
  (promote é fase própria) e sem capa (falha nomeada pré-existente do fetcher
  de capa). Suíte scraper 373 OK. Sem commit.
- **G1.2 rendimento atualizado (2026-12-15 ~02:00):** guarda do detalhe apertada + `HttpFetcher` via `opener.open` corrigidos (suíte scraper 379 OK); dry-run live com hash idêntico (74 arquivos) → tick real 1× (10 criadas + 11 atualizadas, falhas=0): **21 pastas candidatas, 21/21 com `capa.*`, 11/21 com `brief.txt`, CPM preenchido nas 21, 0 `capa_fetch_falhou`** (resta 1 `brief_fetch_failed:docs.google.com`) — detalhe em `scraper-campanhas/progresso.md` §“Rodada dupla final”.

## 2026-12-15 — Settings: tela de config do scraper + remoção dos avisos ⚠ dos cards

### Feito (só `desktop/` + este registro; zero Python tocado nesta rodada)

- **Item Settings ligado:** a sidebar deixou de ter o item inerte — clicar abre
  a tela de Settings (grupo WORKSPACE, visual do redesign mantido; item ganha
  estado ativo/aria-current). A tela de Campaigns fica **montada e oculta**
  (`.oculta`) — voltar preserva estado, e a listagem relê via `ler_estado`
  (chips RF20/pill do YAML vigente). A engrenagem dos chips também abre a tela.
- **Tela de Settings** (quatro cards: Descoberta, Filtros RF20, Tick, Browser):
  listas editáveis de termos de busca e de `status_in` (adicionar/remover por
  linha), numéricos como texto com dica de faixa, caminhos de texto e
  `browser.launch` como checkbox. Botões "Recarregar do arquivo" e "Salvar
  configurações"; sucesso nomeado ("settings/scraper.yaml salvo — chips e pill
  já refletem o arquivo novo") + `ler_estado` de volta; erro volta como texto
  de ação nomeado (`config_valor_invalido:<campo>`, `config_tipo_invalido:…`,
  `config_escrita_invalida`) via `acaoPorErro`, sem traceback/stack.
- **Campos expostos (14)** — espelham tipos/faixas/defaults de
  `app/scraper/config.py`: `discover.searches[].term`;
  `discover.max_new_folders_per_run`, `discover.max_detail_fetches_per_run`,
  `discover.max_refresh_fetches_per_run` (nomes reais do YAML/loader, ≥0);
  `filters.cpm_max_min_cents` (≥0), `filters.budget_remaining_min_cents` (≥0),
  `filters.budget_progress_max_bps` (0–10000), `filters.status_in` (lista não
  vazia); `tick.stale_after_hours` (>0); `browser.port` (1–65535),
  `browser.user_data_dir`, `browser.edge_exe` (texto, vazio ok),
  `browser.launch` (bool), `browser.startup_timeout_ms` (1–120000).
- **Não expostos** (sem campo; preservados intactos pela edição textual e
  listados na própria tela): `schema`, `filters.budget_total_min_cents`,
  `filters.budget_total_max_cents`, `tick.lock_max_age_hours`,
  `browser.profile_dir`, `browser.channel`, `browser.headless` — e qualquer
  chave desconhecida presente/futura.
- **Comandos Rust novos (allowlist):** `ler_config_scraper` (parse estrito dos
  expostos; ausente = defaults do loader; tipo/faixa errado = erro nomeado) e
  `salvar_config_scraper` (recebe só a estrutura tipada `ConfigScraperEdit`;
  valida TODOS os campos contra o loader antes de tocar o arquivo — inválido =
  `config_valor_invalido:<campo>` e arquivo byte-idêntico). **Estratégia de
  escrita:** edição textual dirigida por chave (não re-serializa o YAML) —
  preserva comentários inline, ordem e chaves não expostas/desconhecidas;
  `searches` com mesma contagem troca só o `term` de cada item (chaves extras
  do item sobrevivem), com contagem diferente reconstrói só o bloco
  `searches:`; `status_in` aceita fluxo `[active]` e bloco `- item`, grava em
  fluxo; chave/seção ausente é inserida. Pós-edição, o resultado é relido pelo
  parse estrito e comparado ao pedido antes de gravar; escrita atômica (tmp no
  mesmo dir + rename, fallback remove-destino no Windows), EOL do arquivo
  original preservado.
- **Avisos ⚠ removidos dos cards (item 2):** o frontend não renderiza mais a
  lista `warnings[]` da campanha nos cards (sem linhas `⚠ locale_ptbr`,
  `category_missing`, `hashtags_missing`, `episodes_missing` etc. e sem
  title/tooltip residual). O backend segue gerando/registrando warnings
  normalmente (tick/promote intocados — zero Python nesta rodada); o selo
  "números do grupo — ver detalhe" (`group_match_divergente`, campo separado)
  permanece, assim como o selo `stale` e os warnings de RUN na TICK HISTORY.
  Diagnóstico dos códigos segue em `scraper-campanhas/progresso.md`
  ("Diagnóstico warnings missing", 2026-12-15).

### Testes (execution real; fixtures só em tmp — `settings/scraper.yaml` real só foi lido)

- `cargo test` completo → **32 passed** (28 anteriores + 4 novos:
  `settings_salvar_preserva_comentario_e_chaves_desconhecidas` — comentário do
  topo/linhas editadas + chave desconhecida da raiz e de `filters:` + não
  expostos sobrevivem e os expostos mudam; nenhum tmp residual;
  `settings_valores_invalidos_erro_nomeado_arquivo_intocado` — porta 0/70000,
  bps 10001, cents −1, termo vazio/lista vazia, `status_in` vazia, stale 0,
  startup 120001, teto −5: erro nomeado por campo e bytes idênticos;
  `settings_lista_termos_e_status_substituida_nos_dois_estilos` — bloco↔fluxo e
  contagens de termos; `settings_ler_defaults_e_tipo_errado_nomeado` — ausente
  = defaults, tipo errado = erro nomeado).
- `npm run build` → **OK** (tsc + vite; js 176,22 kB gzip 55,33 kB).
- Suíte Python **não rerodada** (zero Python tocado por esta rodada; o diff de
  `app/` no working tree é pré-existente de outras sessões, incl.
  `app/core/settings.py` e `app/factories/campaign/*` — intocados).
  `settings/scraper.yaml` real não foi escrito nem stageado por esta rodada
  (testes só em tmp via `salvar_config_em`).
- Release SOMENTE via `npx tauri build --no-bundle` (exe rodando foi fechado
  antes do link): `desktop/src-tauri/target/release/clippia-studio.exe` —
  **9.398.272 B, mtime 2026-12-15 14:58:06**.
- Screenshot do release `Temp\opencode\clippia-studio-config.png` (169.916 B,
  PrintWindow, lida de volta): tela principal com **30 candidatas** na
  prateleira real, cards **sem** a lista de warnings ⚠ (só o selo separado
  `⚠ stale · há 11h` permanece), sidebar com Settings clicável, pill/chips do
  YAML atual. **A tela Settings em si não foi capturada** (sem automação de
  clique — conferência ao clicar fica p/ o usuário).

### Débitos

- Cobertos depois, se o usuário pedir: expor `budget_total_*`/`lock_max_age_hours`/
  `browser.profile_dir/channel/headless` (hoje só preservados); exemplo de
  clique real na tela Settings (salvar um campo e ver o chip mudar) fica p/ a
  conferência manual do usuário; `searches` com contagem diferente reconstrói
  o bloco e perde chaves extras por item (documentado no código — mesmo
  contrato do loader, que só lê `term`).
- Sem commit (orquestrador commita); sem tick/decide/Edge reais nesta rodada.
  `graphify update .` ao fim.

## 2026-12-15 — Redesign dos cards de campanha (thumb fit + trilho de stats + faixa-resumo)

### Feito (só `desktop/src/App.tsx` + `App.css` + este registro; zero Rust/Python)

- **Capa grande fit:** caixa de **128px** à esquerda ocupando a altura cheia do
  card (`.capa-box` + `overflow:hidden` no card p/ os cantos internos acompanharem
  `--r-card`), `object-fit: cover`, sem distorção. Sem capa: placeholder do mesmo
  tamanho com monograma (1–2 iniciais da agência, senão do título) + nome da
  agência/título em 2 linhas — nunca o selinho vazio anterior.
- **Miolo:** título + selos (status, decisão, stale, `grupo` tracejado quando
  agrupada), linha agência · categoria · idade, e barra de progresso em
  `.progresso-row` ocupando a largura do miolo (`flex:1`, mín. 80px) com `%` e
  `restante $…` tabulares legíveis ao lado (substitui o grãozinho de 130px e a
  linha `.numeros` inline). Ações inalteradas (Approve/Reject modal/Brief/Open
  folder/Promote 🔒 desabilitado, mesmos handlers/titles).
- **Trilho de estatísticas** à direita (`.trilho-stats`, 152px, divisória
  `border-left` sutil, fundo `--well`): **CPM máx em destaque** (22px),
  Restante e Participantes (ícone+label discretos, números tabulares) — só
  campos que `ler_estado` já expõe por campanha. **Sem campo de total/gasto no
  payload** (`CampanhaUi` no Rust não expõe `budget_total*` — conferido no
  `lib.rs` e no `index.yaml`), então nada de "total" derivado de
  restante/progresso: **zero mudança no Rust** (a interface TS já espelhava o
  payload campo a campo). Campanha agrupada mantém o princípio anterior: trilho
  com `—` (número de grupo nunca apresentado como da campanha) + nota
  "números do grupo — ver detalhe" no miolo.
- **Faixa-resumo** (`.faixa-resumo`, discreta, logo acima da lista e abaixo do
  composer): agregados **no frontend** sobre a lista visível (`visiveis`, já
  filtrada pela busca local) — visíveis, candidatas (decisão relida do
  `decisao.yaml` pelo Rust), CPM médio (média aritmética dos `cpm_max_cents`
  não-nulos, divisor = só não-nulos, formatado `¢` como nos cards), restante
  total (soma dos não-nulos, `dinheiro()`) e participantes (soma) — estes três
  excluindo agrupadas (mesmo princípio do trilho); stale = contagem dos selos.
  Lista vazia → faixa oculta (empty state intacto). Sem invoke/backend novo.
- **Responsivo:** `@media (max-width: 820px)` o trilho quebra p/ baixo do miolo
  (`flex:1 1 100%`, borda superior, stats em linha com wrap) em vez de espremer;
  ≤560px a capa vai a 104px. Tokens/temas claro-escuro preservados (só tokens
  existentes); skeleton acompanhou a capa maior (128×104).

### Campos usados por estatística (origem: payload atual de `ler_estado`)

| Estatística | Campo (`CampanhaUi`) |
|---|---|
| CPM máx (trilho) / CPM médio (faixa) | `cpm_max_cents` |
| Restante (miolo+trilho) / restante total (faixa) | `budget_remaining_cents` |
| Participantes (trilho/faixa) | `participants` |
| Barra + % (miolo) | `budget_progress_bps` |
| Stale (selo/faixa) | `stale` (+ `last_ok_at` p/ idade) |
| Agrupada (selo/nota/trilho `—`) | `grouped` |
| Candidatas (faixa) | `decision` |
| Capa/monograma | `cover_data_uri` (fallback: `agency`/`title`) |

### Validação

- `npm run build` → **OK** (tsc + vite; js 178,37 kB gzip 55,81 kB).
  `cargo test` **não rodado** — zero Rust tocado nesta rodada (32 passed da
  rodada Settings segue a contagem vigente, inalterada).
- `clippia-studio.exe` em execução foi **fechado antes do link**; release
  SOMENTE via `npx tauri build --no-bundle` (4m32s):
  `desktop/src-tauri/target/release/clippia-studio.exe` — **9.398.784 B,
  mtime 2026-12-15 15:18:09**. App fechado limpo ao fim.
- **Screenshot** `Temp\opencode\clippia-studio-cards.png` (258.878 B,
  PrintWindow 1116×789, lida de volta): capa grande com fit nos primeiros cards
  (Carvana/Gurudev, altura cheia, cantos do card), trilho de stats à direita
  (CPM máx 200¢/125¢ em destaque, restante, participantes), miolo com barra
  larga + % + restante, faixa-resumo legível e **nenhum layout estourado**
  (ações quebram em 2 linhas com wrap, como antes).
- **Conferência manual da faixa** (lista visível = busca padrão `podcast`,
  21 cards): CPM médio da faixa **160¢** = soma manual do `index.yaml`
  filtrado (3355¢ ÷ 21 = 159,76¢ → 160¢ ✓); restante total **$52,150** =
  5.215.010¢ ✓; participantes **1,063** = soma manual ✓; stale **21** ✓.
  (Candidatas 20 de 21 visíveis: 1 decisão relida do `decisao.yaml` diverge do
  `decision` do índice — sidebar mostra 30/31 pelo mesmo motivo.)

### Débitos

- Tema claro não capturado nesta rodada (tokens preservados, prova visual só
  no dark); janela estreita (wrap do trilho ≤820px) conferida por CSS, sem
  screenshot redimensionado.
- Sem commit (orquestrador commita); sem tick/decide/Edge reais;
  `settings/scraper.yaml` real e `data/campaigns/` só lidos pela tela.
  `graphify update .` ao fim.

---

## Biblioteca — tela de detalhe da campanha aprovada (2026-12-15)

### Feito (`desktop/src-tauri/src/lib.rs` + `desktop/src/App.tsx` + `App.css`; zero `app/`/Python)

- **Comandos Rust novos (allowlistados, validação antes do disco):**
  `ler_biblioteca`, `ler_detalhe_campanha(rel)`, `abrir_item_campanha(rel, alvo, subRelativo?)`.
  Varredura ÚNICA `varredura_promovidas` (marcador `documentos/campanha.yaml`,
  profundidade tipo/influenciador/campanha, teto 50) alimenta `promovidas`
  (nomes de `ler_estado`, inalterado) e `biblioteca_de` (itens ricos:
  `rel`, tipo, influenciador, campanha, `nome_exibicao` do `title` do
  `campanha.yaml` senão a pasta, `num_clipes` fora de `_fontes/`, capa
  data-URI de `folder.ico`/`capa.*` — ico com sniff próprio `image/x-icon`,
  mesmo teto de 2 MB).
- **`rel` validado no Rust** (1–3 segmentos, sem `..`/absoluto/drive) e
  resolvido sob a raiz canônica `roots.saida` via `caminho_sob_a_raiz` —
  traversal/symlink p/ fora = `caminho_fora_da_prateleira`; pasta sumida =
  `pasta_inexistente`, zero spawn (padrão F4). (rodada corretiva
  pós-revisão): a mesma disciplina vale p/ enumeração — pasta da campanha
  canonicalizada sob a raiz (juncionada p/ fora = pulada de
  `ler_biblioteca`/`promovidas` e recusada no detalhe) e sub-raízes
  `cortes`/`documentos`/`transcricao` + capa/YAMLs só lidos se o canônico
  ficar sob a pasta canônica da campanha (sub-raiz fora = vazia +
  `<sub>_fora_da_campanha`; capa symlink fora = sem capa). Junction legítima
  na própria raiz não quebra (checagem contra a raiz canonicalizada).
- **Detalhe devolvido:** identidade do `campanha.yaml` real (`title`,
  `agency.name` ou string, `category`, `status_text`/`status`, `external_id`
  — ausente/ilegível vira warning `campanha_yaml_ausente|ilegivel`, nunca
  derruba); origem de `.clippia/campanha.json` (`external_id`, `status`,
  `source`, `nome`, `episodio_url` — arquivo ausente = `origem_presente=false`,
  ilegível = warning `origem_ilegivel`); fontes de `documentos/fontes.yaml`
  (`{id,tipo,arquivo,url,offset}` de `url|link|youtube_id|video_id`, `offset_s`) nos estados
  `ok|fontes_ausentes|fontes_ilegivel` (schema ≠ `clippia/fontes/1` = ilegível);
  clipes `.mp4` recursivos sob `cortes/` excluindo qualquer `_fontes`
  (`{relativo,nome,tamanho_bytes,modificado}` epoch s, teto 500 com
  `clipes_truncado`+`clipes_total`); documentos do topo de `documentos/`
  (teto 100, com tamanho); transcrição (nomes do topo de `transcricao/`,
  teto 100 + `transcricao_total`).
- **`abrir_item_campanha`**: alvo enum interno no Rust
  (`pasta_campanha|pasta_documentos|pasta_transcricao|pasta_clipe` com
  sub-relativo validado, `.mp4`); pasta → `explorer.exe <pasta>`; clipe →
  `explorer.exe /select,<arquivo>` (play fica no app padrão do usuário).
  Inexistente = `pasta_inexistente` nomeado, zero spawn.
- **Frontend:** sidebar CAMPAIGNS consome `ler_biblioteca` — itens são
  botões (hover/foco, `aria-current` no aberto) com nome de exibição +
  badge discreto de `num_clipes` quando > 0; "Open shelf folder" intacto.
  Clique abre a tela de detalhe (substitui o main de Campaigns, botão
  Voltar, skeleton de loading): capa/`folder.ico` (placeholder ao erro de
  `<img>`), chips tipo·influenciador·status/categoria/agência, origem
  "prateleira `<external_id>`", seções Fontes (url truncada com title
  completo), Clipes (relativo incl. pasta `C##`, tamanho MB, data, botão
  Abrir; vazio = "Nenhum clipe ainda"), Documentos (nomes + botão pasta),
  Transcrição (contagem + nomes). Erro de leitura = banner nomeado com
  Voltar, nunca tela branca. Campaigns/Settings comportamentalmente
  intocados; Esc também volta do detalhe.

### Estrutura real lida (Cortes, só leitura)

`podcast\inside-deal\ryan-serhant`: `fontes.yaml` schema `clippia/fontes/1`
com `ep1 {arquivo: raw.mp4, offset_s: 0, tipo: download}` (sem url — a
url do episódio está comentada no arquivo; parser Python em
`app/core/sources.py` lê `arquivo/offset_s/tipo`, `writers/fontes.py`
grava `video_id` p/ dedup); `campanha.yaml` com `title`, `agency{name}`,
`status_text`, `external_id`, `category`; `.clippia/campanha.json` SEM
`external_id` (tem `nome`, `episodio_url`, `perfil` — a origem mostrada
cai p/ o `external_id` do `campanha.yaml`); `cortes/<NNN título>/*.mp4`
com `_fontes/` por clipe; `documentos/` 5 arquivos; `transcricao/` topo
com `ep1.{json,srt,txt}` + subpasta `audio/` (fora do topo, como pedido).

### Validação

- `cargo test` completo: **38 passed** (32 anteriores + 6 novos:
  lista+detalhe completos com `_fontes` ignorado, sem marcador não lista,
  traversal recusado, fontes ausente/ilegível/schema-outro nomeados, teto
  de clipes com contagem, resolver do `abrir_item` sem spawn).
- `npm run build` OK (tsc + vite; js 187,41 kB gzip 57,69 kB).
- Nenhum `clippia-studio.exe` rodando antes do link; release SOMENTE via
  `npx tauri build --no-bundle`: `target/release/clippia-studio.exe`
  9.525.248 B, mtime 2026-12-15 15:46.
- **Screenshot** `Temp\opencode\clippia-studio-biblioteca.png` (261.777 B,
  PrintWindow 1116×789, lida de volta): tela principal com a sidebar
  CAMPAIGNS listando as 3 promovidas reais com nome de exibição + badge de
  clipes (`$5,000 Double Coverag…` 10, `Dr. Guillaume Dulude` 1,
  `Theinsidedeal X Ryan S…` 11) — prova de que `ler_biblioteca` lê a
  `roots.saida` real. O clique no item (mouse_event + UIA) não teleguiou
  nesta sessão: **screenshot do detalhe pendente do clique do usuário**.
  App fechado limpo ao fim.

### Débitos

- Play embutido de vídeo na tela de detalhe: fora (clipe abre selecionado
  no Explorer/`/select,`); thumbnails de clipes: fora (só a capa
  `folder.ico`/`capa.*` da campanha); ícones `.ico` podem não renderizar
  em `<img>` em alguns engines — a UI cai p/ placeholder sem erro.
- Sem commit (orquestrador empacota); zero escrita/apagamento/renomeação
  em pasta de campanha (só leitura + Explorer); sem tick/decide/Edge;
  `settings/scraper.yaml` real intocado. `graphify update .` ao fim.

### Migração npm → pnpm (desktop completa + pino no website) — 2026-12-15

- **Pino:** `"packageManager": "pnpm@10.28.2"` em `desktop/package.json` e
  `website/package.json` (casa com o binário global já instalado nesta
  máquina; `corepack enable` NÃO rodado — escreveria shims em
  `C:\Program Files\`; em outras máquinas o corepack resolve pelo pino).
- **`desktop/`:** `node_modules` (layout npm, ~78 MB) e o
  `package-lock.json` ignorado removidos do disco ANTES do install (só
  dentro de `desktop/`); `pnpm-workspace.yaml` novo espelhando o formato
  do `website/` (`allowBuilds: { esbuild: true }` — postinstall do
  esbuild 0.21.5 transitivo do vite rodou no install);
  `pnpm install` gerou `pnpm-lock.yaml` versionável (lockfileVersion
  9.0, 39.925 B / 965 linhas; react 18.3.1, vite 5.4.21,
  `@tauri-apps/cli` 2.13.1, typescript 5.9.3).
- **`tauri.conf.json`:** `beforeDevCommand`/`beforeBuildCommand` →
  `pnpm run dev`/`pnpm run build` (só essas 2 linhas; zero `.rs` tocado
  nesta migração).
- **Validação:** `pnpm run build` OK (`tsc && vite build`; js 187,41 kB
  gzip 57,69 kB — idêntico ao npm); release SOMENTE via
  `pnpm exec tauri build --no-bundle` → **EXIT=0** (o
  `beforeBuildCommand` via pnpm embutiu o frontend;
  `target/release/clippia-studio.exe` 9.524.736 B, mtime 2026-12-15
  16:23:30). Nesta sessão foi preciso prependir
  `%USERPROFILE%\.cargo\bin` ao PATH (cargo fora do PATH default — sem
  isso o tauri-cli falha com "program not found" antes de compilar).
- **Pendências:** conferir o build command do painel do Cloudflare do
  `website/` (config fora do repo; lá só entrou o pino, sem reinstalar);
  `corepack enable` em outras máquinas p/ padronizar; limpeza do cache
  npm global (`%LOCALAPPDATA%\npm-cache`, ~11,1 GB) é decisão separada
  do usuário — NÃO tocada (a entrada `_npx` sustenta o MCP atual).
