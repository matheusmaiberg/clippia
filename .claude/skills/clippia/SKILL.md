---
name: clippia
description: Use SEMPRE antes de rodar qualquer comando da ferramenta Clippia neste projeto — transcrever podcast, achar momentos, montar/renderizar clipes C##, pré-voo, clip-score, swarm de IA, assets, referências ou postagem. O agente tende a escrever `py -3.12 -I -X utf8 app/run.py ...`, que é longo, gasta tokens e ainda ensina os próximos agentes a fazer o mesmo; use esta skill para converter tudo em `clippia <comando>` com saída compacta. Ativa com menções a clippia, clip, render, cuts/C##, campanha, transcrição, Whisper, Shorts, swarm, pré-voo ou qualquer comando deste repositório.
---

# clippia

A ferramenta já está instalada no PATH como `clippia` (instalação editável apontando para a raiz do projeto). **Todo comando deste projeto começa com `clippia`.** `app/run.py` é só o arquivo interno do entry point — não é a forma de chamada.

## Regra de ouro (economia de tokens)

```
Errado: py -3.12 -I -X utf8 app/run.py transcribe --campaign shannon-briggs
Certo:  clippia transcribe --campaign shannon-briggs
```

Se você escreveu `py -3.12` numa chamada, **pare e reescreva com `clippia`**. A forma longa custa ~30 tokens por chamada, polui o histórico e é a origem do problema que esta skill corrige.

- `clippia --help` — índice curto dos comandos (não precisa ler o código para descobrir comando).
- `clippia <comando> --help` — opções de um comando específico; use antes de chutar flags.
- `clippia --version` — conferir instalação.
- `clippia test` — suíte inteira.
- `clippia --compact <comando> ...` — resumo curto; a íntegra fica em `.cache/clippia/<comando>-<timestamp>.log`.
- `clippia --json <comando> ...` — um objeto com `comando`, `status`, `linhas`, `resumo`, `log` e, quando o comando fornece, `dados` estruturados (`mp4`, `dur_s`, `momentos`, `unidades`, `fases`...). Prefira isto a ler saída verbosa.
- `--compact` e `--json` funcionam antes ou depois do comando.

## Mapa de comandos

Fluxo normal (use `--campaign <sufixo>`; o sufixo casa com o fim do caminho da campanha, ex.: `shannon-briggs`, `financial-audit`, `puffco`):

| Objetivo | Comando |
|---|---|
| Transcrever o episódio | `clippia transcribe --campaign <c>` |
| Unidades/"palavras com tempo" | `clippia units --campaign <c>` · `clippia words INI FIM --campaign <c>` |
| Achar momentos sem LLM | `clippia find --method heuristic --campaign <c> --top 10` |
| Preparar/ingerir momento por LLM | `clippia llm-prepare --campaign <c> [--batch-min 20]` → `clippia llm-ingest --campaign <c> --run <id>` |
| Comparar métodos / julgamento cego | `clippia eval ...` · `clippia blind ...` · `clippia score --blind <pasta>` |
| Montar clipe C## | `clippia clip --campaign <c> --id C## --name "..." (--units uA-uB | --moment m### --run <id> | --segs a-b,c-d) --hook "L1|L2" --title "..." --recipe podcasts/split` |
| Pré-voo obrigatório | mesmo `clip`/`render` com `--preflight-only` **antes** de renderizar. Próximo: ler `cuts/C##/_fontes/preflight.md` |
| Renderizar spec existente | `clippia render --campaign <c> --spec <clip.json> --recipe <receita> [--version a]` → depois `clip-score` |
| Medir clipe pronto | `clippia clip-score --campaign <c> --clip C## [--all]` → depois pedir avaliação do usuário |
| Ajustar emendas | `clippia seams --campaign <c> --clip C##` |
| Biblioteca de elementos | `clippia assets-scan` · `assets-check` · `assets-find` · `assets-fetch` |
| Referências de estilo | `clippia ref-add <url> --slug x` · `ref-analyze x` · `ref-style` |
| IA (só modelos `:free`) | `clippia llm-ping` · `clippia llm-models-refresh` · `clippia swarm-run --campaign <c>` · `swarm-status` · `swarm-approve critic` |
| Produção em massa / post | `clippia swarm-make --campaign <c> [--clips C01,C02] [--render]` · `clippia swarm-post --campaign <c> --clip C##` |

Para qualquer flag que não souber, `clippia <comando> --help` — não abra o `.py` para adivinhar.

## Como ler a saída sem gastar tokens

1. Comece com `clippia --compact ...` ou `clippia --json ...`. Só abra o log completo se o resumo for insuficiente.
2. Em `--json`, leia `dados` antes de `resumo`: são campos reais, não texto.
3. Para inspecionar um clipe, use `clippia words`/`clip-score` em vez de `Get-Content` de transcrição inteira.
4. Para pré-voo, leia **só** `cuts/C##/_fontes/preflight.md` (ou o resumo do `--json`), não o `.mp4`, não o episódio inteiro.
5. Nunca faça echo/print de `.env`, `OPENROUTER_API_KEY` ou outras chaves.

## Pré-voo: promessa e limites

- Antes de renderizar clipe novo/alterado, rode `/clip-preflight` e o comando com `--preflight-only`. ERRO no `preflight.md` bloqueia; `--ignore-preflight` só com decisão explícita do usuário.
- **O exit code de `--preflight-only` ainda é 0 mesmo com ERROs.** Leia os ERROs no arquivo/`--json`; não use o código de saída como veredito.
- Validação de interlúdios tem uma porta única (`validate_interludes`): o mesmo spec dá o mesmo resultado no pré-voo e no render. Se um render ainda barrar depois de pré-voo limpo, isso é bug — reporte, não contorne.
- Corte estendido (≥4 trechos **e** ≥40 s) sem `phases` no `clip.json` agora dá ERRO `fases_obrigatorias`.
- `sem_janela_camera` é AVISO quando um trecho tocado não tem janela em `cameras.json` (camera.plan não aplicado).

## Regras duras do projeto (valem mais que a conveniência)

- `content/` é **local e gitignored**: campanhas, `assets/` e `referencias/` moram lá. Nunca versionar, nunca apagar sem confirmar.
- `content/<campanha>/raw/` é **somente leitura**; nunca escrever, mover ou apagar nada dentro dele, nem alterar `.llc` original.
- Regras de marca, hashtags, logo e câmera são **por campanha** (`REGRAS.md` + `campanha.json` da campanha em foco). Não herdar de outra.
- Sem vídeo/imagem/voz gerados por IA, sem imagem negativa/enganosa do convidado, texto de tela em inglês.
- Todo clipe sai em `split` por padrão; `standard` só se o pré-voo permitir. Nunca sobrescreva uma versão entregue — crie `-a`, `-b`, ...
- Não apagar nada (incluindo cache) sem confirmação do usuário.

## Resposta esperada

Ao executar algo, reporte: comando `clippia ...` usado, caminhos gerados, o que falhou e o que ficou pendente. Se uma sugestão sua envolver `py -3.12 ... app/run.py`, converta antes de enviar.
