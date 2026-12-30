# Design: helper de próximo comando (IA nunca adivinha)

Data: 2026-12-30. Evidência: `log-mining-report.md` (109k linhas de log varridas)
+ `post-surface-report.md` (mapa da superfície post) — temp do controller.

## Problema (provado no log)

- 24,9% dos comandos terminam `erro` **sem nome** (1.052/4.220); a IA lê
  "falhou", nunca o porquê nem o conserto.
- Só 1/92 segmentos de status termina com `próximo: <comando>`.
- `post-send` 44% erro vs `post-job` 4%; `submit-queue` só foi chamado 8x na
  vida, 2 dias depois das falhas — o caminho confiável era invisível.
- `workflow status` ignora o wait (zero leitura de `job.json`); facebook é
  inválido no `post-job` mas válido no `submit-queue`; manual 23 manda o
  fluxo velho.

## Abordagens consideradas

- **A. Só help/manual**: barato, mas help não sabe o estado — a IA continua
  adivinhando o próximo passo entre comandos.
- **B. Helper dono-único + última linha em todo comando post (escolhida)**:
  `proximo_passo()` no `postjob.py` lê os 2 estados vivos
  (`coletar_posts_publicados`) + relógio e devolve o comando exato; cada
  comando post termina com `proximo passo: clippia ...`. Molde = o que o
  `post-upload` já faz (`postsend.py:2225,2319`).
- **C. Novo comando `post-status`**: mais um nome pra IA errar; o helper B
  cabe nos comandos existentes.

## Escopo (B)

1. **Helper** `proximo_passo(campanha, state_dir, clip=None, platform=None)`
   no `postjob.py`: decide da fila paga (`ORDEM_PLATAFORMAS`, nunca facebook)
   + estados: próximo `post-job --phase <fase>`; verify done e antes do
   `submit_at` → texto "aguarde até <submit_at>; depois rode
   `clippia submit-queue ... --submit`"; due → comando exato; expired →
   `--force-expired` nomeado (nunca como default); tudo done → linha de fim.
2. **Última linha** `proximo passo: ...` em: `post-job` (todos os modos,
   incl. `--phase status`), `submit-queue` (agregado + `dados["proximo_passo"]`),
   `post-send` (dry-run → com `--confirm`; pós-envio → coleta/submit),
   `post` (modos `--status`/`--mark-*`/`--check-profiles` reusam o cálculo
   que já existe em `postflow.py:676-699`), `contentrewards-links`
   (caminho OK), `delete-post --phase status`.
3. **Erros nomeados no fim**: todo `SystemExit` da família post imprime antes:
   `ERRO <nome>: <causa 1 linha>. rode: <comando corrigido>` onde houver
   conserto; shape `{erro, causa, rode}` também em `dados` no `--json`
   quando o comando já devolve dados.
4. **Workflow**: `fases.json` ganha fase `submit_queue` (`manual: true`,
   comando `submit-queue --campaign {campaign}`) DEPOIS de `post_send`;
   `<C##>` literal aceito (sem placeholder novo). `manual:true` é a trava —
   `workflow run` nunca submete sozinho.
5. **Facebook**: `post-job` aceita `facebook` na borda + regex em
   `validar_url_publica`/`_video_id_da_url` (reel URL), OU rejeita nomeado
   nos 3 aceitantes. Decisão na implementação: caminho provado = aceitar
   (reel `/reel/<id>`), porque `submit-queue`/`post-send` já aceitam e o
   C002/FB real existe. Fora da fila paga do CR por padrão do perfil.
6. **Docs**: errata curta — AGENTS.md ganha 1 linha (fluxo novo = post-job →
   submit-queue; wait 20min) e manual 23 §2 ganha bloco do fluxo novo
   (sem reescrever o velho). Help de `post-job`/`submit-queue` ganha seção
   "Fluxo" (objetivo, próximo comando, o que não fazer).

## Fora de escopo

Agendador do Windows (OK explícito separado); unificar os 2 estados vivos
(só ler os dois); mudar knobs/gates do hardening P0.

## Verificação

Testes fake-first por tarefa (comportamento, não mock): helper cobre
due/scheduled/expired/sem-job/legado-sem-submit_at; última linha presente em
cada comando da família; erro nomeado com `rode:`; workflow status mostra
a fase nova e run continua parando nela. Suíte do recorte verde + smokes
list-only kazlic.
