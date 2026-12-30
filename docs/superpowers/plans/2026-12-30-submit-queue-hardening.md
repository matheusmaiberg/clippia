# Submit-queue hardening (P0) — plano

Endurecer a fila de submit atrasado (`clippia submit-queue`, commit base `766192b`)
reusando os YAMLs de controle existentes. Três tarefas sequenciais, TDD, fake-first.

## Global Constraints

- Reuso de YAMLs (decisão do usuário): knobs novos moram em
  `settings/campaigns.yaml` → `posting_profiles.kazlic`, validados pelo loader
  `app/core/settings.py` (whitelist + validação nomeada, molde `submit_delay_min`).
  Estado runtime por plataforma mora em `.clippia/post/<CLIP>/job.json`
  (intent/tentativas/historico, escrita atômica via `save_job`/`core.atomicio`).
  NÃO escrever estado de controle em `documentos/campanha.yaml` (gerado pelo
  scraper) nem em `documentos/posts.yaml` (índice gerado a partir dos jobs).
- Fake-first absoluto: zero rede real, zero conta/CR/Whop real, zero exclusões,
  zero re-posts. Testes só com seams/fakes em diretórios temp.
- `submission_id` só com evidência real lida; nunca inventado.
- Fail-closed: estado ilegível/ausente bloqueia nomeado — inclusive com
  `--force-expired` (force só levanta o bloqueio `expirada`).
- TDD obrigatório: escrever o teste, ver falhar pelo motivo esperado (RED
  registrado no relatório da tarefa), implementar o mínimo (GREEN), suíte do
  recorte verde antes de commitar.
- Commits locais por tarefa na branch `feat/bot-discord-mvp`, sem push.
  Só arquivos da tarefa. `settings/campaigns.yaml` já tem hunks do usuário
  não-commitados (tiktok kazlic + `tiktok_exists: true`) — preservar, nunca
  reverter. NÃO tocar nem commitar `settings/accounts.yaml`,
  `profiles/kazlic.yaml`, `docs/prds/` e `.bak-*`.
- Hook `pre-commit` do bot aponta para script inexistente (pré-existente):
  se o commit falhar só por isso, usar `--no-verify` e registrar no relatório.
- Compat: jobs legados sem os campos novos devem carregar normalmente
  (`.get`/setdefault, nunca `KeyError`).
- Graphify: o controller roda `graphify update .` ao final; implementador não.

### Task 1: Knobs de config + gates fail-closed

Arquivos: `app/core/settings.py`, `settings/campaigns.yaml`,
`app/factories/campaign/postjob.py` (`submit_gate`),
`app/factories/campaign/submitqueue.py` (`classificar_item`),
testes `app/tests/test_settings.py`, `test_postjob.py`, `test_submit_queue.py`.

- Settings: whitelist de `_posting_profiles_campanhas` ganha `submit_lock` e
  `submit_max_attempts`. `submit_lock`: `type is bool` senão `SystemExit`
  nomeado; ausente = `True` explícito no item. `submit_max_attempts`:
  `type is int` entre 1..10 senão `SystemExit` nomeado; ausente = `3` explícito.
  Molde: o bloco `submit_delay_min` existente.
- `settings/campaigns.yaml` kazlic declara `submit_lock: true` e
  `submit_max_attempts: 3` (preservar hunks tiktok já presentes na árvore).
- `postjob.submit_gate`: depois de verify+URL, validar o relógio publicado:
  `raw = published_at or uploaded_at`; se `not raw` ou `_parse_iso(raw) is None`
  → bloqueio nomeado `published_at_invalido: ... (submit bloqueado; corrija o
  estado)`. Só então expirado, depois `submit_at` ilegível, depois cedo-demais.
  `--force-expired`/`submit_force_expired` continua levantando SOMENTE o gate
  com `"expirada"` na nota — `published_at_invalido` e `submit_at_invalido`
  bloqueiam mesmo forçados.
- `submitqueue.classificar_item`: precedência `invalido` PRIMEIRO quando
  `submit_at` presente e ilegível OU `published_at` ausente/ilegível
  (`PF._dt(published_at) is None`); depois expired/scheduled/due como hoje.
- Testes (RED primeiro): bounds de `submit_lock`/`submit_max_attempts`
  (defaults, ok, `SystemExit` nomeado em tipo errado e fora de faixa); kazlic
  real declara os dois valores; gate `published_at_invalido` com lixo e com
  vazio; gate invalido NÃO liberado por force (via `_run_submit` e/ou fila);
  `classificar_item`: expirado+`submit_at` lixo → `invalido` (não `expired`);
  publicado lixo+vazio de submit_at → `invalido`; fronteiras atuais intactas
  (submit_at==agora due; 30:00 due; +1s expired).
- Rodar recorte: `test_submit_queue test_postjob test_settings test_post_send
  test_postdelete test_cli_registry test_postflow`.

### Task 2: Lock cross-processo da fila (instância única)

Arquivos: `app/factories/campaign/submitqueue.py`, `app/tests/test_submit_queue.py`.

- Helper de trava em `submitqueue.py`: arquivo `<state_dir>/submit-queue.lock`
  travado com lock de SO não-bloqueante (`msvcrt.locking` LK_NBLCK no Windows;
  `fcntl.flock LOCK_EX|LOCK_NB` caso POSIX). A morte do processo libera o lock
  sozinho — sem lógica de PID/stale.
- A trava é adquirida SOMENTE quando `submit=True` e o knob resolvido não é
  `False` (`perfil.submit_lock`, default `True` quando ausente — perfis de
  teste `{}` travam). Listagem (sem `--submit`) nunca trava nem escreve.
- Lock indisponível → `SystemExit` nomeado
  (`submit_queue_lock: ...; nada enviado`) ANTES de qualquer chamada
  externa/seam. Liberação em `finally` (unlock + close).
- Sem polling/sleep: uma tentativa, falhou = nomeado.
- Testes (RED primeiro): trava externa segurada (outro handle via helper do
  módulo ou msvcrt direto no teste, skipif não-Windows se preciso) →
  `cmd_submit_queue --submit` levanta nomeado com ZERO chamadas ao seam; após
  liberar, a run submete normal; list-only passa mesmo com a trava segurada e
  não cria/usa o lock; segunda run sequencial liberada funciona.
- Rodar recorte completo como na Task 1.

### Task 3: Intent/outbox + tentativas/stuck no job.json

Arquivos: `app/factories/campaign/submitqueue.py`,
`app/factories/campaign/postjob.py` (só se `_platform_new` precisar do campo
novo), `app/tests/test_submit_queue.py`.

- Antes da ÚNICA chamada externa do item (seam ou caminho real), com o gate já
  aprovado: reler o job, `tentativas` atual (campo que já existe no schema e
  nunca é incrementado); se `tentativas >= max` (knob `submit_max_attempts` do
  perfil, default 3) → resultado `bloqueado_stuck` nomeado, ZERO chamada externa.
- Senão gravar ANTES de chamar: `plat["submit_intent"] = {"clip", "platform",
  "url", "at", "attempt": tentativas+1}`, `plat["tentativas"] += 1`, evento no
  `historico` da plataforma no formato já usado pelo postjob, e `save_job`
  atômico imediato.
- Falha/sem-evidência: intent PERMANECE (é a prova da janela de tentativa).
- Sucesso (`done`): limpar `submit_intent` (None) ANTES do `save_job` final,
  preservando `tentativas`.
- Adoção (ledger/job com URL igual): caminho de adoção também limpa o intent
  ao marcar done (inclusive o fallback de registro direto do `_adotar`).
- Na próxima run, intent existente NÃO bloqueia retry por si só: adoção por
  URL continua primeiro; sem evidência, o fluxo due tenta de novo até o teto.
- Testes (RED primeiro): seam lê `job.json` do disco DURANTE a chamada e vê
  intent+attempt 1+tentativas 1; seam que levanta exceção → intent persistido;
  rerun com evidência no ledger (formato dos testes existentes) → adotado com
  zero chamadas ao seam e intent limpo; 3 runs falhando → 4ª `bloqueado_stuck`
  com total de chamadas ao seam == 3; sucesso limpa intent e preserva
  `tentativas == 1`.
- Rodar recorte completo como na Task 1 + smoke list-only
  `clippia submit-queue --campaign kazlic` (zero escrita).
