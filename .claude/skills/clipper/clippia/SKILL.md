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

Se você escreveu `py -3.12` numa chamada, **pare e reescreva com `clippia`**. A forma longa custa ~30 tokens por chamada, polui o histórico e é a origem do problema que esta skill corrige.

- `clippia --help` — índice curto dos comandos (não precisa ler o código para descobrir comando).
- `clippia <comando> --help` — opções de um comando específico; use antes de chutar flags.
- `clippia --version` — conferir instalação.
- `clippia test` — suíte inteira.
- `clippia --compact <comando> ...` — resumo curto; a íntegra fica em `.cache/clippia/<comando>-<timestamp>.log`.
- `clippia --json <comando> ...` — um objeto com `comando`, `status`, `linhas`, `resumo`, `log`, `log_jsonl` e, quando o comando fornece, `dados` estruturados (`mp4`, `dur_s`, `momentos`, `unidades`, `fases`...). Prefira isto a ler saída verbosa.
- **Logger centralizado:** todo comando grava `.cache/clippia/<comando>-<timestamp>.jsonl` com eventos `STEP/INFO/WARN/ERROR/ARQUIVO/METRICA/FIM` (tempo decorrido, contexto e caminhos; segredos mascarados). Em `--compact`, a última linha mostra `-> log: ... · eventos: ...jsonl`. Factories podem chamar `from core import log as logevt; logevt.step(...)` sem receber logger. Leia o `.jsonl` quando precisar saber **o que** o comando fez, não só o resumo.
- `--compact` e `--json` funcionam antes ou depois do comando.

## Mapa de comandos

Fluxo normal (use `--campaign <sufixo>`; o sufixo casa com o fim do caminho da campanha, ex.: `shannon-briggs`, `financial-audit`, `puffco`):

| Objetivo | Comando |
|---|---|
| **Fluxo inteiro (comece aqui)** | `clippia workflow status --campaign <c> [--episode <e>]` (o que está pronto/falta/espera você e o próximo comando exato) · `workflow run [--until FASE]` (executa as fases automáticas e PARA na manual) · `workflow phase <nome>` · `workflow make --ids m001,m002 [--render]`. Nunca roda `clip-review`, `gatilhos-approve` nem render sem `--render`. Os comandos abaixo `download-episode`, `transcribe`, `units`, `align`, `clip`, `render` estão fora da `--help`, mas funcionam (`clippia <cmd> --help`) |
| Transcrever o episódio | `clippia transcribe --campaign <c>` |
| Unidades/"palavras com tempo" | `clippia units --campaign <c>` · `clippia words INI FIM --campaign <c>` |
| Achar momentos sem LLM | `clippia find --method heuristic --campaign <c> --episode <ep> --top 10` (lê `runs/erros.jsonl`; `--no-feedback` desliga) |
| Gritos/reações (áudio) | `clippia signals --campaign <c> --episode <ep> [--top 20] [--force]` (liga por campanha via `campanha.json.sinais`) |
| Auditar erros de um clipe | `clippia clip-audit --campaign <c> --clip C## [--refresh-preflight]` → `_fontes/erros.json` + `runs/erros.jsonl` |
| Preparar/ingerir momento por LLM | `clippia llm-prepare --campaign <c> [--batch-min 20]` → `clippia llm-ingest --campaign <c> --run <id>` |
| Comparar métodos / julgamento cego | `clippia eval ...` · `clippia blind ...` · `clippia score --blind <pasta>` |
| Montar clipe C## | `clippia clip --campaign <c> --id C## --name "..." (--units uA-uB | --moment m### --run <id> | --segs a-b,c-d) --hook "L1|L2" --title "..." --recipe podcasts/split` |
| Pré-voo obrigatório | mesmo `clip`/`render` com `--preflight-only` **antes** de renderizar. Próximo: ler `cortes/C##/_fontes/preflight.md` |
| Renderizar spec existente | `clippia render --campaign <c> --spec <clip.json> --recipe <receita> [--version a]` → depois `clip-score`. Prova visual barata antes do render final: `--contact-sheet` (540 px em `_fontes/<v>/contact.jpg`, sem MP4/loudnorm; reutiliza se só `music` mudou) |
| Medir clipe pronto | `clippia clip-score --campaign <c> --clip C## [--all]` → depois pedir avaliação do usuário |
| Ajustar emendas | `clippia seams --campaign <c> --clip C##` |
| Biblioteca de elementos | `clippia assets-scan` · `assets-check` · `assets-find` · `assets-fetch` |
| Baixar B-roll de um clipe | `clippia download-asset --campaign <c> --clip C## --url <link> --start <s> --dur <s> --note "o que aparece"` → `<campanha>/assets/<ep>/broll/<arquivo>` (assets são POR EPISÓDIO) + folha `<arquivo>.frames.jpg` no `_manifest/`; **não existe sidecar `.meta.json`**: os metadados (`source`, `defaults`, `visual` em inglês) vão embutidos no item do `assets/<ep>/_manifest/manifesto.json`, com `defaults.ai_generated` já `false` (download é footage real) e `visual` preenchido pela visão da folha (revisão humana em `visual.sensitive`/`read_by`); o mesmo fonte+trecho já descrito no episódio é reutilizado sem baixar de novo. Referencie no `clip.json` (`broll[].file`) como `asset:<sha12>` (12 primeiros chars do sha1 no manifesto; caminho absoluto também vale) (B-roll: ≤ 2 s na tela, 1 a cada 15 s no mínimo; o pré-voo lista os slots) |
| Baixar o episódio | `clippia download-episode --campaign <c> --url <link>` → `bruto/` (só por pedido explícito do usuário) |
| Referências de estilo | `clippia ref-add <url> --slug x` · `ref-analyze x` · `ref-style` |
| IA (NVIDIA direto, qualquer modelo) | `clippia llm-ping` · `clippia llm-models-refresh` · `clippia swarm run --campaign <c> [--episode <id> ou all]` · `clippia swarm metrics` (gera `documentos/moments.md`, só nota, sem portão) |
| Produção em massa / post | `clippia swarm make --campaign <c> --ids m001,m002 [--render]` (receita `simple-plus` + `broll.md`) |
| Pacote de postagem (título/descrição/tags) | `clippia swarm post --campaign <c> --clip C## [--spec <nome>]` gera `*.post.json` em `_fontes/<v>/` (o `post-send` lê esse pacote ou `post.json` post/1, **não** o `post.md`); `clippia post-seo --campaign <c> --clip C##` gera/valida só o `seo.md` (não alimenta o post-send) |
| Postar no grupo (Postiz) | `clippia postiz-accounts --campaign <c>` (confere grupo/contas) · `clippia post-send --campaign <c> --clip C##` = **dry-run** (só mostra); publicar = mesmo comando com `--confirm`; agendar com `--when +Nh`; plataformas limitadas com `--platforms youtube,tiktok,...`; post/approve manuais continuam só do usuário (`clip-review`, `gatilhos-approve`) |
| Gatilhos da campanha | `clippia gatilhos-draft --campaign <c> [--if-needed]` (pula se `documentos/gatilhos.yaml` já válido; grava só em `.clippia/runs/`) · `clippia gatilhos-approve --campaign <c> [--run <id>] [--replace]` (sem `--run` = mais recente; comando manual do usuário) · `clippia gatilhos-show --campaign <c>` |

Campanha `fortnite-creative`: use `--recipe gaming/split-uefn` (webcam em cima, gameplay embaixo, título via HyperFrames,
sem logo). `--hook "LINHA 1|LINHA 2"` em inglês com EXTRAEMILY/EMIRU e ≤24 caracteres por linha. Legenda desligada por
padrão; para ligar, coloque `"overrides": {"captions": {"enabled": true}}` no `clip.json`. As lives ficam em `bruto/` e são
declaradas em `documentos/fontes.yaml` (`raw.mp4` = download da live, `edited.mp4` = exportado). Com 2+ lives, `--episode`
é obrigatório; os tempos dos momentos são relativos ao arquivo escolhido (offset em `fontes.yaml`).

Para qualquer flag que não souber, `clippia <comando> --help` — não abra o `.py` para adivinhar.

## Como ler a saída sem gastar tokens

1. Comece com `clippia --compact ...` ou `clippia --json ...`. Só abra o log completo se o resumo for insuficiente.
2. Em `--json`, leia `dados` antes de `resumo`: são campos reais, não texto.
3. Para inspecionar um clipe, use `clippia words`/`clip-score` em vez de `Get-Content` de transcrição inteira.
4. Para pré-voo, leia **só** `cortes/C##/_fontes/preflight.md` (ou o resumo do `--json`), não o `.mp4`, não o episódio inteiro.
5. Nunca faça echo/print de `.env`, `OPENROUTER_API_KEY` ou outras chaves.

## Pré-voo: promessa e limites

- Antes de renderizar clipe novo/alterado, rode `/clip-preflight` e o comando com `--preflight-only`. ERRO no `preflight.md` bloqueia; `--ignore-preflight` só com decisão explícita do usuário.
- **O exit code de `--preflight-only` ainda é 0 mesmo com ERROs.** Leia os ERROs no arquivo/`--json`; não use o código de saída como veredito.
- Validação de interlúdios tem uma porta única (`validate_interludes`): o mesmo spec dá o mesmo resultado no pré-voo e no render. Se um render ainda barrar depois de pré-voo limpo, isso é bug — reporte, não contorne.
- Corte estendido (≥4 trechos **e** ≥40 s) sem `phases` no `clip.json` agora dá ERRO `fases_obrigatorias`.
- `sem_janela_camera` é AVISO quando um trecho tocado não tem janela em `cameras.json` (camera.plan não aplicado).

## Regras duras do projeto (valem mais que a conveniência)

- Saídas em `C:\Users\mathe\Videos\Cortes\<influenciador>\<campanha>\`: `bruto/` (fontes, só leitura), `cortes/C##/` (únicos gerados), `transcricao/`, `documentos/REGRAS.md` + `documentos/fontes.yaml`, e `.clippia/` (runs/cache/config, gravado pelo sistema). Fonte única: `settings/*.yaml`. Nenhuma flag de CLI muda output.
- `bruto/` (e o legado `content/**/raw/`) é **somente leitura**; nunca escrever, mover ou apagar nada, nem alterar `.llc` original. `content/` é legado e local/gitignored.
- Regras de marca, hashtags, logo e câmera são **por campanha** (`documentos/REGRAS.md` + `.clippia/campanha.json` da campanha em foco). Não herdar de outra.
- Sem vídeo/imagem/voz gerados por IA, sem imagem negativa/enganosa do convidado, texto de tela em inglês.
- Não há receita padrão obrigatória (a receita vem da campanha/decisão do usuário). Nunca sobrescreva uma versão entregue — crie `-a`, `-b`, ...
- Não apagar nada (incluindo cache) sem confirmação do usuário.

## Resposta esperada

Ao executar algo, reporte: comando `clippia ...` usado, caminhos gerados, o que falhou e o que ficou pendente. Se uma sugestão sua envolver `py -3.12 ... app/run.py`, converta antes de enviar.
