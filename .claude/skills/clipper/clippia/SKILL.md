---
name: clippia
description: Use SEMPRE antes de rodar qualquer comando da ferramenta Clippia neste projeto — transcrever podcast, achar momentos, montar/renderizar clipes C##, pré-voo, clip-score, swarm de IA, assets, referências ou postagem. O agente tende a escrever `py -3.12 -I -X utf8 app/run.py ...`, que é longo, gasta tokens e ainda ensina os próximos agentes a fazer o mesmo; use esta skill para converter tudo em `clippia <comando>` com saída compacta. Ativa com menções a clippia, clip, render, cortes/C##, campanha, transcrição, Whisper, Shorts, swarm, pré-voo ou qualquer comando deste repositório. (Edição fina de Short novo = skill `concat`; esta skill prepara e fecha o ciclo — ver Roteamento.)
---

# clippia

A ferramenta já está instalada no PATH como `clippia` (instalação editável apontando para a raiz do projeto). **Todo comando deste projeto começa com `clippia`.** `app/run.py` é só o arquivo interno do entry point — não é a forma de chamada.

**Sync da skill:** esta pasta no repo (`.claude/skills/clipper/clippia/`) é a fonte; a cópia global sincroniza com `.\.claude\skills\clipper\clippia\install.ps1 -Apply` + `-Check` verde após editar. A sessão global só recarrega na próxima sessão.

## Roteamento (quem faz o quê — leia antes de montar/renderizar)

| Tarefa | Skill dona |
|---|---|
| Coleta, transcrição, unidades, momentos, assets/B-roll de campanha, pré-voo | **clippia** (esta) |
| **Editar Short novo** (cuts, legendas, B-roll na tela, títulos, efeitos, export) | **concat** (`.claude/skills/clipper/concat/`) — caminho principal desde 20/12/2026 (PRD `apoio-ao-editor` D1) |
| `clip`/`render` da fábrica (receitas YAML) | legado opcional sob demanda — **não** é o caminho padrão de clipe novo |
| Registrar MP4 manual, `post-send`, Content Rewards | **clippia** (ponte: MP4 nasce em `cortes/00# titulo/` + `_fontes/post.yaml`) |

Se o pedido é “monta/renderiza esse clipe” **com edição nova**, a edição é do `concat`; o `clippia` entra antes (preparar) e depois (registrar/postar/CR). Detalhe de comando/post/CR: `referencias/comandos.md`.

## Regra de ouro (economia de tokens)

```
Errado: py -3.12 -I -X utf8 app/run.py transcribe --campaign shannon-briggs
Certo:  clippia transcribe --campaign shannon-briggs
```

Se você escreveu `py -3.12` numa chamada, **pare e reescreva com `clippia`**. A forma longa custa ~30 tokens por chamada, polui o histórico e é a origem do problema que esta skill corrige.

- `clippia --help` — índice completo de **todos** os comandos registrados (não precisa ler o código para descobrir comando; nenhum comando fica oculto).
- `clippia <comando> --help` — opções de um comando específico; use antes de chutar flags.
- `clippia --version` — conferir instalação.
- `clippia test` — suíte inteira.
- `clippia --compact <comando> ...` — resumo curto; a íntegra fica em `.cache/clippia/<comando>-<timestamp>.log`.
- `clippia --json <comando> ...` — um objeto com `comando`, `status`, `linhas`, `resumo`, `log`, `log_jsonl` e, quando o comando fornece, `dados` estruturados (`mp4`, `dur_s`, `momentos`, `unidades`, `fases`...). Prefira isto a ler saída verbosa.
- **Logger centralizado:** todo comando grava `.cache/clippia/<comando>-<timestamp>.jsonl` com eventos `STEP/INFO/WARN/ERROR/ARQUIVO/METRICA/FIM` (tempo decorrido, contexto e caminhos; segredos mascarados). Em `--compact`, a última linha mostra `-> log: ... · eventos: ...jsonl`. Factories podem chamar `from core import log as logevt; logevt.step(...)` sem receber logger. Leia o `.jsonl` quando precisar saber **o que** o comando fez, não só o resumo.
- `--compact` e `--json` funcionam antes ou depois do comando.
- **Config global das engines:** `settings/engines.yaml` (`whisper.model/threads/block_s`, `sheets.highlights_per_minute/highlights_top_k`) — precedência flag de CLI > este arquivo > default do código; valor malformado = erro nomeado. O handoff do EP lista valor efetivo, fonte e todos os knobs que podem ser mudados.

## Mapa de comandos

Fluxo normal (use `--campaign <sufixo>`; o sufixo casa com o fim do caminho da campanha, ex.: `shannon-briggs`, `financial-audit`, `puffco`):

| Objetivo | Comando |
|---|---|
| **Fluxo inteiro (comece aqui)** | `clippia workflow status --campaign <c> [--episode <e>]` (o que está pronto/falta/espera você e o próximo comando exato) · `workflow run [--until FASE]` (executa as fases automáticas e PARA na manual) · `workflow phase <nome>` · `workflow make --ids m001,m002 [--render]`. Nunca roda `clip-review`, `gatilhos-approve` nem render sem `--render`. Ao terminar — inclusive quando para na fase manual — o `run` gera `documentos/handoff-<ep>.md` em inglês (onde está tudo + config efetiva com fonte + knobs + próximos passos, para repassar ao usuário); `workflow handoff-ep` gera sob demanda. `--parallel-highlights` roda a sheet de highlights (ffmpeg local) junto do bloco swarm. A `--help` raiz lista **todos** os comandos registrados, incl. `download-episode`, `transcribe`, `units`, `align`, `clip`, `render`, `highlights` |
| Transcrever o episódio | `clippia transcribe --campaign <c>` (wav ausente é extraído automaticamente da fonte declarada em `fontes.yaml`; sem legendas de plataforma o `workflow run` cai para o Whisper sozinho em vez de abortar) |
| Sheet visual de garimpo | `clippia highlights --campaign <c> --episode <e> [--per-minute N \| --top-k K]` → par `transcricao/audio/highlights-<ep>.jpg/.json` (melhor frame por bucket de 60/N s com `--per-minute`, ou top-K global; fase automática do workflow após `moments`; vídeo resolvido via `fontes.yaml`; defaults em `settings/engines.yaml` `sheets.*`) |
| Unidades/"palavras com tempo" | `clippia units --campaign <c>` · `clippia words INI FIM --campaign <c>` |
| Achar momentos sem LLM | `clippia find --method heuristic --campaign <c> --episode <ep> --top 10` (lê `runs/erros.jsonl`; `--no-feedback` desliga) |
| Gritos/reações (áudio) | `clippia signals --campaign <c> --episode <ep> [--top 20] [--force]` (liga por campanha via `campanha.json.sinais`) |
| Auditar erros de um clipe | `clippia clip-audit --campaign <c> --clip C## [--refresh-preflight]` → `_fontes/erros.json` + `runs/erros.jsonl` |
| Preparar/ingerir momento por LLM | `clippia llm-prepare --campaign <c> [--batch-min 20]` → `clippia llm-ingest --campaign <c> --run <id>` |
| Comparar métodos / julgamento cego | `clippia eval ...` · `clippia blind ...` · `clippia score --blind <pasta>` |
| Montar clipe C## | `clippia clip --campaign <c> --id C## --name "..." (--units uA-uB | --moment m### --run <id> | --segs a-b,c-d) --hook "L1|L2" --title "..." --recipe podcasts/split` |
| Pré-voo obrigatório | mesmo `clip`/`render` com `--preflight-only` **antes** de renderizar (ou `--strict` para exit≠0 com ERRO). Próximo: ler `cortes/C##/_fontes/<v>/preflight.md` (legado: flat `_fontes/preflight.md`) |
| Renderizar spec existente | `clippia render --campaign <c> --spec <clip.json> --recipe <receita> [--version a]` → depois `clip-score`. Prova visual barata antes do render final: `--contact-sheet` (540 px em `_fontes/<v>/contact.jpg`, sem MP4/loudnorm; reutiliza se só `music` mudou) |
| Medir clipe pronto | `clippia clip-score --campaign <c> --clip C## [--all]` → depois pedir avaliação do usuário |
| Ajustar emendas | `clippia seams --campaign <c> --clip C##` |
| Biblioteca de elementos | `clippia assets-scan` · `assets-check` · `assets-find` · `assets-fetch` · **Garimpo de B-roll faltante (processo do subagente):** `referencias/garimpo-broll.md` — biblioteca primeiro, Shorts sem texto na tela depois, download só oficial e reprovação na folha |
| Buscar B-roll por conceito (biblioteca + clip.cafe) | `clippia asset-search "<descricao EN>" [--scope visual\|dialog\|both] [--limit N]` → `dados{library,external}` (clip.cafe via requisição JSON `?phrasefind=`, sem DOM; denylist filtrada; `--json` devolve os candidatos) — detalhe em `referencias/garimpo-broll.md` passo 2 |
| Baixar B-roll de um clipe | `clippia download-asset --campaign <c> --clip C## --url <link> --start <s> --dur <s> --note "o que aparece"` **ou** `--from clipcafe:<id> --concept "<o que aparece>"` (preview por folha escolhe a janela; mesma cauda folha→visão→manifesto com `origin`) (+ `--with-audio` p/ manter a trilha — grava `technical.has_audio` E transcreve as palavras do trecho no item como `transcript` (model/language/segments com w/s/e/p, tempos relativos ao início do arquivo; status ok/error/skipped — falha não derruba o download; `--no-transcribe` dispensa; reuso com áudio sem transcript faz backfill; `--refresh` re-transcreve); `--refresh` p/ baixar de novo ignorando reuso/colisão: preserva o antigo como `<nome>.bak-<ts>` ao lado e troca o sha1 do item) → `<campanha>/assets/<ep>/broll/<arquivo>` (assets são POR EPISÓDIO) + folha `<arquivo>.frames.jpg` no `_manifest/`; **não existe sidecar `.meta.json`**: os metadados (`source`, `defaults`, `visual` em inglês) vão embutidos no item do `assets/<ep>/_manifest/manifesto.json`, com `defaults.ai_generated` já `false` (download é footage real) e `visual` preenchido pela visão da folha (revisão humana em `visual.sensitive`/`read_by`); o mesmo fonte+trecho já descrito no episódio é reutilizado sem baixar de novo. Referencie no `clip.json` (`broll[].file`) como `asset:<sha12>` (12 primeiros chars do sha1 no manifesto; caminho absoluto também vale) (B-roll: ≤ 2 s na tela, 1 a cada 15 s no mínimo; o pré-voo lista os slots) |
| Baixar o episódio | `clippia download-episode --campaign <c> --url <link>` → `bruto/` (só por pedido explícito do usuário) |
| Referências de estilo | `clippia ref-add <url> --slug x` · `ref-analyze x` · `ref-style` |
| IA (NVIDIA direto, qualquer modelo) | `clippia llm-ping` · `clippia llm-models-refresh` · `clippia swarm run --campaign <c> [--episode <id> ou all]` · `clippia swarm metrics` (gera `documentos/moments.md`, só nota, sem portão) |
| Produção em massa / post | `clippia swarm make --campaign <c> --ids m001,m002 [--render]` (receita `simple-plus` + `broll.md`) |
| Pacote de postagem (título/descrição/tags) | Fonte canônica = `_fontes/post.yaml` (`post/1`), gerado por `clippia post-build --campaign <c> --clip C##` (ou `swarm post`); `post.md` é derivado — nunca edite o `.md`. `*.post.json` é legado (fallback). `post-seo` está **deprecado** (alias de `post-build`, não alimenta nada) |
| Postar (Postiz × browser, em paralelo) | `post-check` limpo → `post-send` **dry-run** → **OK do usuário** → `post-send --confirm` (TikTok browser-first no Edge pessoal via browse/Bridge ∥ demais Postiz primeiro, fallback browser 1x em falha clara, ambíguo sem retry, dedupe estrito; imediato = `--when +0m` (`--again` só quando já postado)) → `contentrewards-links --submit` em **≤30 min** (roteia Whop × Content Rewards por destino; `dados.destino`) — **nunca** poste às cegas (sem `--platforms` = todas conectadas no grupo). Detalhe/flags: `referencias/comandos.md` §§Métodos de postagem + Postagem paralela + Content Rewards/Whop; fluxo TikTok: `referencias/tiktok.md` |
| Registrar MP4 manual (Concat→Clippia) | MP4 nasce em `cortes/00# titulo/<nome da timeline>.mp4` + `_fontes/post.yaml` (`post/1`); monte com `post-build` quando houver spec, senão autoral completo validado por `post-check` (schema mora na skill `concat` §Destino do MP4 — dono único) |
| Gatilhos da campanha | `clippia gatilhos-draft --campaign <c> [--if-needed]` (pula se `documentos/gatilhos.yaml` já válido; grava só em `.clippia/runs/`) · `clippia gatilhos-approve --campaign <c> [--run <id>] [--replace]` (sem `--run` = mais recente; comando manual do usuário) · `clippia gatilhos-show --campaign <c>` |

Campanha `fortnite-creative`: ver `referencias/comandos.md` §campanha fortnite (receita, hook, fontes.yaml) — detalhe de campanha não mora na rota genérica.

Para qualquer flag que não souber, `clippia <comando> --help` — não abra o `.py` para adivinhar.

## Como ler a saída sem gastar tokens

1. Comece com `clippia --compact ...` ou `clippia --json ...`. Só abra o log completo se o resumo for insuficiente.
2. Em `--json`, leia `dados` antes de `resumo`: são campos reais, não texto.
3. Para inspecionar um clipe, use `clippia words`/`clip-score` em vez de `Get-Content` de transcrição inteira.
4. Para pré-voo, leia **só** `cortes/C##/_fontes/<v>/preflight.md` (ou o resumo do `--json`), não o `.mp4`, não o episódio inteiro.
5. Nunca faça echo/print de `.env`, `OPENROUTER_API_KEY` ou outras chaves.

## Pré-voo: promessa e limites

- Antes de renderizar clipe novo/alterado, rode `/clip-preflight` e o comando com `--preflight-only`. ERRO no `preflight.md` bloqueia; `--ignore-preflight` só com decisão explícita do usuário.
- **O exit code de `--preflight-only` ainda é 0 mesmo com ERROs.** Leia os ERROs no arquivo/`--json`; não use o código de saída como veredito.
- Validação de interlúdios tem uma porta única (`validate_interludes`): o mesmo spec dá o mesmo resultado no pré-voo e no render. Se um render ainda barrar depois de pré-voo limpo, isso é bug — reporte, não contorne.
- Corte estendido (≥4 trechos **e** ≥40 s) sem `phases` no `clip.json` agora dá ERRO `fases_obrigatorias`.
- `sem_janela_camera` é AVISO quando um trecho tocado não tem janela em `cameras.json` (camera.plan não aplicado).

## Regras duras do projeto (valem mais que a conveniência)

- Saídas em `C:\Users\mathe\Videos\Cortes\<tipo>\<influenciador>\<campanha>\`: `bruto/` (fontes, só leitura), `cortes/C##/` (layout novo `{num:03d} {titulo}` onde aplicável), `transcricao/`, `documentos/REGRAS.md` + `documentos/fontes.yaml`, e `.clippia/` (runs/cache/config, gravado pelo sistema). Fonte única: `settings/*.yaml`. Nenhuma flag de CLI muda output.
- `bruto/` (e o legado `content/**/raw/`) é **somente leitura**; nunca escrever, mover ou apagar nada, nem alterar `.llc` original. `content/` é legado e local/gitignored.
- Regras de marca, hashtags, logo e câmera são **por campanha** (`documentos/REGRAS.md` + `.clippia/campanha.json` da campanha em foco). Não herdar de outra.
- Sem vídeo/imagem/voz gerados por IA, sem imagem negativa/enganosa do convidado, texto de tela em inglês.
- Não há receita padrão obrigatória (a receita vem da campanha/decisão do usuário). Nunca sobrescreva uma versão entregue — crie `-a`, `-b`, ...
- Não apagar nada (incluindo cache) sem confirmação do usuário.

## Resposta esperada

Ao executar algo, reporte: comando `clippia ...` usado, caminhos gerados, o que falhou e o que ficou pendente. Se uma sugestão sua envolver `py -3.12 ... app/run.py`, converta antes de enviar.
