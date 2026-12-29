# PRD - Postagem como cola ?nica (IA-first)

- **Status:** em andamento (Fases 1-3 implementadas em 2026-12-18; Fase 3 CR assistido testada com runners falsos — sessão real no Content Rewards pendente do usuário)
- **Data:** 2026-12-18
- **Prioridade:** alta (reduzir fric??o/erro operacional na postagem)
- **Escopo:** orquestra??o do fluxo de postagem j? existente. N?o muda gera??o de conte?do SEO, n?o muda Postiz/Content Rewards.

## 1. Contexto e problema

Quem opera a postagem ? a IA/agente. Hoje o fluxo exige v?rios comandos/flags e a IA erra/retrya, o que atrasa mais que a postagem em si.

Comandos atuais (granulares): `post-build`, `post-check`, `post-send` (dry-run por padr?o; `--confirm` envia), `contentrewards-links/--submit`. O envio j? l? `post.yaml` can?nico e bloqueia stale/ERRO de preflight; o registro `.clippia/postiz/C##.json` e o tracking guardam o envio.

Problema real: n?o falta capacidade; falta **cola autom?tica** com defaults vindos dos arquivos e parada s? em gate humano.

## 2. Objetivo

Um ?nico comando de inten??o (workflow) que execute a cola **check ? dry-run ? (confirma??o) ? send ? coleta link ? CR**, com zero decis?o desnecess?ria para a IA.

### Princ?pio de opera??o (IA-first)

- **Agrupar comandos determin?sticos** em um fluxo ?nico por inten??o; granular s? debug.
- **IA decide o m?ximo** (resolver defaults, validar, executar pr?ximos passos seguros).
- **Humano entra s? em 3 pontos:** (1) selecionar clipe/momento, (2) aprovar clipe, (3) IA em d?vida real (ambiguidade/risco/decis?o de produto).

## 3. N?o-objetivos

- N?o postar automaticamente sem confirma??o expl?cita (`--confirm`/decis?o humana).
- N?o gerar/reescrever copy de SEO aqui.
- N?o automatizar `clip-review`/`gatilhos-approve`.
- N?o exigir que a IA escolha flags quando o valor j? existe em arquivo.

## 4. Solu??o proposta

### 4.1 Fluxo orquestrado (comando ?nico)

Entrada m?nima: `--campaign --clip` (ou s? contexto do clipe quando j? resolvido pelo workflow). Demais valores por default do arquivo.

Passos:
1. **Check (bloqueante).** Valida `post.yaml` + `post.md` x pol?tica/spec vigente. Stale/ERRO ? para com mensagem nomeada + pr?ximo passo ?nico (`post-build`/ajuste).
2. **Dry-run (sem efeito).** Resolve conta/integra??o, vers?o/MP4, visibilidade, when, texto/coment?rio a partir de `post.yaml`/`campanha.json`/`saida.json`/registro. Exibe resumo determin?stico. Nada enviado.
3. **Gate humano de envio.** Sem `--confirm`: encerra em dry-run com ?pronto para enviar; confirme?. Com `--confirm`: segue.
4. **Send.** Executa envio real (caminho atual de `post-send`). Atualiza registro/tracking.
5. **Coleta `releaseURL`.** L? resposta/registro; se faltar, coleta com wait limitado.
6. **CR.** Prepara plano; submiss?o s? com confirma??o expl?cita (`--submit`/passo marcado). Mostra deadline envio+30min.

### 4.2 Regras de seguran?a

- `post.yaml` ? can?nico; `post.md` derivado; fluxo n?o edita copy.
- Stale/post inv?lido/preflight ERRO = parar antes de envio.
- Confirma??o expl?cita s? em envio (e submiss?o CR). Check/dry-run/coleta s?o read-only.
- Falha parcial (enviou mas CR falhou) = reportar estado + pr?ximo passo ?nico; n?o reenviar cego.

### 4.3 Crit?rio de interface (IA-first)

- Interface padr?o: comando de inten??o (`workflow clip upload` / nome final) que encadeia as etapas; comandos granulares ficam para debug.
- **Zero flag quando o valor j? existe**: campanha/clip/conta/vers?o/visibilidade/texto/when default v?m de arquivos. Flag s? override expl?cito.
- Sa?da determin?stica por etapa: `OK/ERRO/PENDENTE` + motivo nomeado + artefato + pr?ximo passo ?nico.
- Nenhum ?recomendar pr?ximo comando? como fluxo principal; o workflow executa o pr?ximo passo seguro automaticamente at? o gate.

## 5. Fases

### Fase 1 - Cola guiada (sem publicar impl?cito)
- Um comando roda check + dry-run completo e para pedindo confirma??o. Nada enviado.
- **Aceite:** IA executa 1 comando; v? tudo que vai sair; n?o precisa montar flags.

### Fase 2 - Encadeamento p?s-confirma??o
- Com `--confirm`, encadeia send real ? coleta releaseURL com wait limitado.
- **Aceite:** envio confirmado termina com link ou pend?ncia nomeada + deadline CR.

### Fase 3 - CR assistido
- **Status (2026-12-18):** implementada — plano CR automatico apos a coleta (`dados.plano_cr`, dedupe pelo ledger local, sem rede); sem `--submit` nada e submetido e fica pendencia nomeada (`cr_status=PENDENTE`, `cr_motivo=cr_nao_submetido|cr_dry_run`, `cr_proximo_passo`); com `--submit`, comprovantes ok vao para `contentrewards_submissoes` e falhas para `contentrewards_falhas` no registro `.clippia/postiz/C##.json` (escrita atomica), com proximo passo unico na falha parcial. Cobertura: `app/tests/test_contentrewards.py` (Submit) com runners falsos, zero rede. Pendente do usuario: sessao real no Content Rewards (login + primeira submissao real confirmada).
- Plano CR autom?tico ap?s coleta; submiss?o s? com confirma??o expl?cita.
- **Aceite:** comprovante gravado; falha parcial preserva evid?ncia.

## 6. Riscos e mitiga??o

| Risco | Impacto | Mitiga??o |
|---|---|---|
| Publica??o acidental | post errado no ar | dry-run default; confirma??o expl?cita; resumo mostra conta/arquivo/texto |
| Texto stale publicado | legenda n?o bate com v?deo | bloqueio `post_stale` + post-check |
| M?ltiplas contas/plataformas | enviar na errada | resumo mostra integra??o/conta por plataforma |
| releaseURL demora | perder janela CR 30min | coleta com wait limitado + deadline + link manual |
| Falha ap?s envio | estado inconsistente | registro postiz como fonte; pr?ximo passo ?nico; n?o reenviar cego |


## 8. Aprendizados (C009 guillaume-dulude ep1)

- `post-send`/Postiz pode devolver "agendado" mas falhar na plataforma (TikTok app n?o aprovado; IG/FB permiss?es/reconex?o). S? YouTube publicou; repost exigiu deletar/repostar (risco duplicata YT).
- Janela CR 30 min perdida no 1? envio; repost manual necess?rio. CR submit via perfil dedicado falhou por login; browser real foi inst?vel (tabs/paste/dialog stale).
- `swarm post` pegou spec de `_fontes/a` (find_draft/layout novo) enquanto vigente/promovido era `k` ? `post_stale`. Risco alto de postar metadado do spec errado (foi rebaseado manualmente).
- Post/SEO stale por edi??o de spec p?s-render exige `post-build --refresh` + `post-check` antes de postar.
- Falta feedback de polling/estado por plataforma no console (logs s? em `.cache/clippia/ultimas-1000.log`).

## 7. Rela??o com outros PRDs

- `workflow-pendencias-pos-make`: garante clipe pronto antes de postar.
- `momentos-promessa-viewer` / `clip-variants`: qualidade do conte?do; postagem s? distribui.
- `avisos-regras-desacoplamento`: gates/avisos consistentes.
