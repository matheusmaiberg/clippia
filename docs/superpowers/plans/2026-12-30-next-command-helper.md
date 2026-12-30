# Helper de próximo comando — plano

Spec: `docs/superpowers/specs/2026-12-30-next-command-helper-design.md`
(aprovação do usuário: "Desacopla tudo e resolve tudo pra mim amor?").
Evidência: mineração do log (~109k linhas JSONL em `.cache/clippia/**`,
4.220 finais não-teste) + mapa da superfície post — relatórios em
`%TEMP%\opencode\log-mining-report.md` e `post-surface-report.md`.

## Global Constraints

- Desacoplado (pedido explícito do usuário): UM dono novo —
  `app/factories/campaign/nextstep.py` com `proximo_passo(...)` puro +
  `imprimir_proximo_passo(...)`. Os comandos só chamam e imprimem; nenhum
  comando monta string de próximo passo por conta própria nos pontos tocados.
  `workflow` NÃO importa factories (restrição existente, `workflow/upload.py:4`):
  workflow consome via dado (`fases.json`) ou via saída do subprocesso.
- Fake-first: zero rede real/conta/CR, zero exclusões, zero submissões reais
  nos testes (só seams/fakes/temp). Smoke vivo só list-only.
- TDD por tarefa: RED registrado no relatório da tarefa antes do código;
  suíte do recorte verde antes de commitar.
- Commits locais por tarefa em `feat/bot-discord-mvp`, sem push; só arquivos
  da tarefa. NÃO tocar: `settings/accounts.yaml`, hunks do usuário em
  `settings/campaigns.yaml` (tiktok kazlic — preservar, nunca reverter),
  `profiles/kazlic.yaml`, `docs/prds/`, `.bak-*`.
- Hook `pre-commit` pré-existente quebrado (`scripts/check-no-console.mjs`
  ausente): `--no-verify` só se for a única causa; registrar no relatório.
- Compat: jobs legados sem `submit_at`/`tentativas`/`submit_intent` fluem
  (`.get`/setdefault, nunca `KeyError`); `submit_lock`/`submit_delay_min`
  (hardening P0, commits `4d89ea1..c55605c`) intactos.
- Fila paga = `ORDEM_PLATAFORMAS` de `postflow.py:48` (youtube, instagram, x,
  tiktok via `tiktok_exists`); helper NUNCA sugere facebook como etapa de
  postagem, mesmo aceito nos comandos.
- Graphify: controller roda `graphify update .` no fechamento.

### Task 1: `nextstep.py` — dono único do próximo passo

Criar `app/factories/campaign/nextstep.py`:

- `proximo_passo(campanha, state_dir, *, clip=None, platform=None, agora_iso="") -> dict`
  retornando `{"texto": str, "comando": str, "estado": str}`.
  Lê via donos únicos: `postjob.coletar_posts_publicados(state_dir, perfil)` +
  `postjob.load_job` + relógio de `postflow` (`restantes_s`/`faltam_s`/
  `dentro_janela`/`deadline_de`). Perfil resolvido por
  `postflow.resolver_perfil` quando trivial (mesmo molde do submitqueue);
  falha de resolução = `{}` fail-safe.
- Decisão (ordem): sem candidato publicado e sem job → estado `sem_post`:
  comando `clippia post-job --campaign <c> --clip <C##>` (clip dado ou
  `<C##>` literal). Job com fase pendente → `fase_pendente`: comando
  `clippia post-job --campaign <c> --clip <C#> --platform <p> --phase <fase>`
  da PRIMEIRA plataforma da fila paga com fase não-done (ordem
  `ORDEM_PLATAFORMAS`, respeitando `tiktok_exists` do perfil via
  `montar_fila` quando disponível).
- verify done + submit pendente: antes do `submit_at` → `scheduled`:
  texto nomeia o instante ("aguarde até <submit_at>") e o comando exato
  `clippia submit-queue --campaign <c> [--clip <C#> --platform <p>] --submit`;
  due (dentro da janela) → mesmo comando sem texto de espera;
  expired → comando com `--force-expired` nomeado como aceite explícito
  (nunca default silencioso). Tudo submitted → `concluido` sem comando.
- `imprimir_proximo_passo(...)`: imprime **por último**:
  `proximo passo: <comando>` ou, quando não há comando executável agora,
  `proximo passo: <texto com o instante> (rode: <comando>)`.
  Aceita `dados: dict | None` p/ gravar `dados["proximo_passo"]`.
- Registrar o módulo no `factory.json` da campaign se esse registro listar
  módulos (conferir o molde; se listar só comandos, NÃO inventar entrada).
- Testes `app/tests/test_nextstep.py` (RED primeiro): job fake em temp —
  sem job/sem post; fase pendente (upload); verify+submit_at futuro
  (scheduled com instante no texto); due; expired (comando traz
  `--force-expired` e texto diz aceite explícito); tudo submitted;
  legado sem `submit_at` (due imediato, sem KeyError); facebook nunca
  sugerido como etapa; clip/platform filtros.
- Recorte: `test_nextstep test_postjob test_submit_queue test_postflow
  test_settings test_cli_registry`.

### Task 2: últimas linhas nos comandos post + erros nomeados

Arquivos: `postjob.py`, `submitqueue.py`, `postsend.py`, `postflow.py`,
`postdelete.py` (só `--phase status` + bônus 1 linha), testes existentes.

- `post-job`: fim de `cmd_post_job` (todos os modos, incl. `--phase status`)
  termina com `imprimir_proximo_passo` ANTES do return; a linha atual
  `próximo: {next_action}` (`postjob.py:873-874`) sai (dono único manda).
  `dados`/retorno ganha `proximo_passo` quando o comando devolve dados.
- `submit-queue`: antes do return E antes do raise agregado, linha final via
  helper + `dados["proximo_passo"]` (molde `dados` atual `:635-639`).
  List-only também imprime (due → com `--submit`; scheduled → instante).
- `post-send`: dry-run termina `proximo_passo` com `--confirm` montado no
  molde `_confirm_cmd` (`postsend.py:2225`); pós-envio aponta coleta/submit
  (molde `_cmd_submit:1956`). Retorno `None` hoje → devolver dict mínimo
  `{"proximo_passo": ...}` SEM quebrar callers (conferir quem consome o
  retorno; se algum caller espera None, manter None e só imprimir).
- `post`: modos `--status`/`--mark-*`/`--check-profiles` imprimem a linha
  final reusando o cálculo existente (`postflow.py:676-699`) via helper
  quando o helper cobrir o caso; se o helper não cobrir um modo, imprimir o
  cálculo atual nesse modo (sem duplicar lógica nova).
- `contentrewards-links`: caminho OK (`postsend.py:2140-2145`) ganha a
  linha final via helper.
- `delete-post --phase status`: linha final via helper quando houver ledger.
- Erros nomeados: nos pontos tocados, `SystemExit` imprime antes
  `ERRO <nome>: <causa 1 linha>. rode: <comando corrigido>` quando houver
  conserto conhecido (mínimo: destino não resolvido, lock ocupado,
  plataforma inválida, `--episode` obrigatório nos comandos tocados).
  Não reescrever mensagens históricas fora dos pontos tocados.
- Helps: `post-job`/`submit-queue` ganham seção "Fluxo" no `description`
  do parser: objetivo em 1 linha, próximo comando típico, o que NÃO fazer
  (não submeter antes do submit_at; não forçar expired sem OK).
- Testes (RED primeiro): cada comando tocado termina com `proximo passo:`
  como última linha não-vazia (capturar stdout nos testes existentes ou
  novos); `submit-queue` dados traz a chave; erro de destino traz
  `ERRO ... rode:`.
- Recorte completo: `test_submit_queue test_postjob test_settings
  test_post_send test_postdelete test_cli_registry test_postflow
  test_nextstep`.

### Task 3: workflow + facebook + docs

Arquivos: `app/factories/workflow/fases.json`, `workflow/cli.py` (só se
precisar), `postflow.py` (`_URL_RES`/`validar_url_publica`), `postjob.py`
(validação de plataforma na borda + `_video_id_da_url`), `AGENTS.md`,
`docs/planejamento/arquitetura/23-manual-operacional-agente.md`, testes
`test_workflow*`/`test_postflow.py`/`test_postjob.py` existentes.

- **workflow**: fase `submit_queue` após `post_send` em `fases.json`:
  `{"nome":"submit_queue","comando":["submit-queue","--campaign","{campaign}"],
  "precisa":["documentos/posts.yaml"],"gera":["documentos/posts.yaml"],
  "manual":true,"motivo":"submit no CR/Whop apos o atraso (publicacao ja feita)"}`.
  Ajustar `post` se necessário p/ o próximo do status alcançar `post_send`
  quando o clipe já tem post-job iniciado — NÃO mudar semântica de `pronta`
  global; mínimo: documentar no motivo que o passo real é `post-job` e o
  status imprime o comando válido. Se `cli.py` precisar de qualquer código
  novo p/ isso, PARAR e reportar como concern (dado primeiro).
- **facebook**: `postjob` aceita `facebook` na validação da borda
  (molde: mesma tupla do submitqueue) E `validar_url_publica` ganha regex
  de reel (`facebook.com/reel/<id>` e `/watch?v=`) + `_video_id_da_url`
  extrai o id. Fora da fila paga por padrão: `ORDEM_PLATAFORMAS` inalterado.
  Testes: verify de reel facebook válido; URL de facebook lixo rejeitada
  nomeado; `--platform facebook` no post-job não levanta SystemExit de
  plataforma.
- **Docs (errata curta, sem reescrever o manual)**:
  - `AGENTS.md` §0: 1 bullet com o fluxo novo
    (`clippia post-job` → publica → `submit_at` ~20min →
    `clippia submit-queue --submit`), ponteiro p/ a spec.
  - `23-manual...` §2: bloco novo no topo da seção "Fluxo novo (kazlic e
    marcas browse)" com a ordem exata e as 3 proibições (não submeter cedo,
    não forçar expired sem OK, não usar `post-send` como caminho da marca).
    Não apagar o fluxo velho (Postiz segue válido p/ outras campanhas).
- Smoke final (relatar): `clippia workflow status --campaign kazlic
  --episode ep2` mostra a fase; `clippia submit-queue --campaign kazlic`
  list-only termina com `proximo passo:`; `clippia post-job --help` mostra
  a seção Fluxo.
- Recorte completo como na Task 2.

### Task 4: Git hygiene (`.gitignore` + `doctor`, sem limpeza destrutiva)

Pedido do usuário (2026-12-30): "o controle de arvores merge e commit" está
errado. Auditoria provada: 23 `.bak-*` untracked poluem status; regra atual
`*.bak` (`.gitignore:47`) NÃO cobre os nomes reais; ~30 branches locais,
7 worktrees, 5 `backup/*`, 3 stashes, 2 upstreams `gone`;
`feat/bot-discord-mvp` sem upstream (33 commits sem backup remoto).

Arquivos: `.gitignore`, `app/factories/doctor/cli.py` (+ helpers puros no
mesmo arquivo, molde `avaliar_fsmonitor`), testes do doctor existentes.

- `.gitignore`: regra p/ os nomes reais E p/ a família:
  `*.bak-*` e `*.bak-*.*` (cobre `settings.py.bak-2026-12-23-1417` e
  `backfill.py.bak-20261223-154141.py`). Manter a linha `*.bak` existente.
  Prova: `git check-ignore -v` casa os 3 nomes amostrados; `git status`
  deixa de listar os 23 (arquivos seguem no disco — NADA é apagado aqui).
- `doctor`: seção git-hygiene com funções puras testáveis
  (`avaliar_...` molde `avaliar_fsmonitor`): (a) `.bak-*` untracked > 0 →
  AVISO com contagem + conserto (`git check-ignore` / regra no .gitignore);
  (b) branches com upstream `gone` → AVISO nomeando; (c) branch atual sem
  upstream ou ahead não-pushada → AVISO com `git push -u origin <branch>`
  como texto (doctor NUNCA pushia sozinho); (d) worktrees além do principal
  e stashes → INFO com contagem. Tudo leitura (`git branch -vv`,
  `git worktree list --porcelain`, `git stash list`, `git status --porcelain`)
  — zero escrita no repo pelo doctor.
- Testes (RED primeiro): parsing puro das saídas git injetadas
  (fixture strings) — gone detectado, sem-upstream detectado, bak count,
  repo limpo = OK. Sem git real nos testes unitários (molde dos testes
  atuais do doctor; conferir padrão existente).
- FORA (OK explícito separado do usuário): apagar `.bak-*` do disco,
  apagar branches/stashes/worktrees, push, consertar hook do clippia-bot
  (outro repo).
- Recorte: testes do doctor + `test_cli_registry` + smoke
  `clippia doctor` (só leitura; relatar a seção nova).
