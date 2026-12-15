---
name: clippia
description: Use SEMPRE antes de rodar qualquer comando da ferramenta Clippia neste projeto — transcrever podcast, achar momentos, montar/renderizar clipes C##, pré-voo, clip-score, swarm de IA, assets, referências ou postagem. O agente tende a escrever `py -3.12 -I -X utf8 app/run.py ...`, que é longo, gasta tokens e ainda ensina os próximos agentes a fazer o mesmo; use esta skill para converter tudo em `clippia <comando>` com saída compacta. Ativa com menções a clippia, clip, render, cortes/C##, campanha, transcrição, Whisper, Shorts, swarm, pré-voo ou qualquer comando deste repositório.
---

# clippia

A ferramenta já está instalada no PATH como `clippia` (instalação editável apontando para a raiz do projeto). **Todo comando deste projeto começa com `clippia`.** `app/run.py` é só o arquivo interno do entry point — não é a forma de chamada.

## Regra de ouro (economia de tokens)

```
Errado: py -3.12 -I -X utf8 app/run.py transcribe --campaign shannon-briggs
Certo:  clippia transcribe --campaign shannon-briggs
```

Se você escreveu `py -3.12` numa chamada, **pare e reescreva com `clippia`** (~30 tokens por chamada).

- `clippia --help` — índice curto. `clippia <comando> --help` — opções do comando; use antes de chutar flags. `clippia --version` — conferir instalação. `clippia test` — suíte inteira.
- `clippia --compact <comando> ...` (resumo curto; íntegra no log rolante `.cache/clippia/ultimas-1000.log`) ou `--json` (um objeto com `comando`/`status`/`resumo`/`log`/`log_jsonl` e, quando houver, `dados` estruturados — prefira `dados` a ler saída verbosa). Funcionam antes ou depois do comando. Todo comando grava `.cache/clippia/<comando>-<ts>.jsonl` (eventos `STEP/INFO/WARN/ERROR/ARQUIVO/METRICA/FIM`); leia o `.jsonl` quando precisar saber **o que** o comando fez.
- Nunca abra `.py` para adivinhar flag: `<comando> --help` primeiro. Nunca faça echo/print de `.env` ou chaves.

## Fluxo essencial

> Mapa estendido (assets, B-roll, find/signals, eval/blind, fortnite-creative, limites do pré-voo, logger): **manual operacional** `docs/planejamento/arquitetura/23-manual-operacional-agente.md` (Apêndice B) + docs `arquitetura/NN` por tema. Passo a passo ponta a ponta com tempos e armadilhas: manual 23 §§0–6.

Fluxo normal (use `--campaign <sufixo>`; o sufixo casa com o fim do caminho da campanha):

| Objetivo | Comando |
|---|---|
| **Fluxo inteiro (comece aqui)** | `clippia workflow status --campaign <c> [--episode <e>]` (pronto/falta/espera + próximo comando exato) · `workflow run [--until FASE]` (executa automáticas, PARA nas manuais) · `workflow phase <nome>` · `workflow make --ids m001,m002 [--render]`. Nunca roda `clip-review`, `gatilhos-approve` nem render sem `--render`. Fora da `--help` principal mas funcionais: `download-episode`, `transcribe`, `units`, `align`, `clip`, `render` |
| Transcrever | `clippia transcribe --campaign <c>` (default NÃO-batched; antes, `clippia doctor --fix [--apply]` p/ fsmonitor órfão — manual 23 §1.3) |
| Unidades / palavras por trecho | `clippia units --campaign <c>` · `clippia words INI FIM --campaign <c>` |
| Momentos (swarm) | `clippia swarm run --campaign <c> [--episode <id>]` → `documentos/moments.md` (só nota, sem portão) |
| Montar clipe C## | `clippia clip --campaign <c> --id C## --name "..." (--units uA-uB \| --moment m### --run <id> \| --segs a-b,c-d) --hook "L1\|L2" --title "..." --recipe podcasts/split` |
| Pré-voo (obrigatório) | mesmo `clip`/`render` com `--preflight-only` **antes** de renderizar → ler `cortes/C##/_fontes/<v>/preflight.md` |
| Renderizar spec | `clippia render --campaign <c> --spec <clip.yaml> --recipe <receita> [--version a]` |
| Medir clipe pronto | `clippia clip-score --campaign <c> --clip C## [--all]` → pedir avaliação do usuário |
| Criar campanha | `clippia campaign-init --campaign <apelido>` (apelido de `settings/campaigns.yaml`; nenhuma CLI o cria) |
| Coletar campanha no CR | `clippia scraper collect <url>` (URL forçada, bypass discover) · `decide <external_id> aprovar --destino tipo/influenciador/campanha` · `promote --confirm <plan_sha1>` · `project --campaign <apelido>` |
| Baixar episódio | `clippia download-episode --campaign <c> --url <link>` → `bruto/` (só por pedido explícito) |
| Postagem (fonte única) | `clippia post-build --campaign <c> [--clip C##\|--all] [--refresh]` (gera `_fontes/post.yaml`; `post.md` é derivado, nunca editar) · `post-check` (só leitura; ERRO ⇒ exit≠0) · `post-send --confirm` p/ publicar (sem `--confirm` = dry-run) · `post-seo` **DEPRECADO** (alias de `post-build`) |
| Submeter no CR | `clippia scraper submit --campaign <alias> --url <link>`; se falhar, caminho manual browser do manual 23 §2 |

## Como ler a saída sem gastar tokens

1. Comece com `--compact`/`--json`; só abra o log completo se o resumo não bastar.
2. Inspecionar clipe: `words`/`clip-score`, nunca transcrição inteira via `Get-Content`. Pré-voo: só o `preflight.md` (ou `resumo` do `--json`), nunca o `.mp4`.
3. Frame/conferência visual e limites do pré-voo: manual 23 §§3–4 e Apêndice B.

## Pré-voo: o mínimo

- Antes de renderizar clipe novo/alterado: skill `/clip-preflight` + `--preflight-only`. ERRO no `preflight.md` bloqueia; `--ignore-preflight` só com decisão explícita do usuário.
- **O exit code de `--preflight-only` é 0 mesmo com ERROs** (exceção: `swarm make --ids` ≠0 em falha; `reprovado_no_preflight` continua 0). Leia os ERROs no arquivo/`--json`.
- Detalhe (interlúdios porta única, `fases_obrigatorias`, b-roll/`dead_air` da `dark-motivation`, câmera em wide): manual 23 Apêndice B + `docs/planejamento/arquitetura/08-momentos-e-prevoo.md`.

## Regras duras do projeto (curtas; texto completo no `AGENTS.md` raiz)

- Saídas em `C:\Users\mathe\Videos\Cortes\<tipo>\<influenciador>\<campanha>\` (fonte única `settings/*.yaml`; nenhuma flag de CLI muda output): `bruto/` só leitura, `cortes/C##/` único gerado, `transcricao/`, `documentos/REGRAS.md`+`fontes.yaml`, `.clippia/` interno (não editar à mão).
- Regras de marca/hashtags/logo/câmera são **por campanha** — não herdar de outra.
- Sem vídeo/imagem/voz gerados por IA, sem imagem negativa/enganosa do convidado, texto de tela em inglês.
- Sem receita padrão obrigatória (vem da campanha/decisão do usuário). Nunca sobrescrever versão entregue — criar `-a`, `-b`, …
- Não apagar nada (incluindo cache) sem confirmação do usuário.

## Resposta esperada

Ao executar algo, reporte: comando `clippia ...` usado, caminhos gerados, o que falhou e o que ficou pendente. Se uma sugestão envolver `py -3.12 ... app/run.py`, converta antes de enviar.
