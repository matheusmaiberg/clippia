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
- `clippia --compact <comando> ...` — resumo curto; a íntegra vai para o único log rolante `.cache/clippia/ultimas-1000.log` (UTF-8 com BOM, no máximo as últimas 1000 linhas entre comandos; o campo `log` do resumo aponta para ele).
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
| Pré-voo obrigatório | mesmo `clip`/`render` com `--preflight-only` **antes** de renderizar (o `clip --preflight-only` agora também persiste o spec em `_fontes/<v>/clip.json`, sem renderizar). Próximo: ler `cortes/C##/_fontes/<v>/preflight.md` (durável da versão; legado pode estar no flat `_fontes/preflight.md`). `--id` aceita `005`/`5` e normaliza para `C005` |
| Renderizar spec existente | `clippia render --campaign <c> --spec <clip.json> --recipe <receita> [--version a]` → depois `clip-score` |
| Medir clipe pronto | `clippia clip-score --campaign <c> --clip C## [--all]` → depois pedir avaliação do usuário |
| Ajustar emendas | `clippia seams --campaign <c> --clip C##` |
| Biblioteca de elementos | `clippia assets-scan` · `assets-check` · `assets-find [--campaign C|--domain D|--all-domains]` · `assets-fetch` · `assets-describe [--pending|--force] [--folder X]` (visão NVIDIA preenche `visual` v2 em inglês + `domains`/`not_for`; cache por sha1 da imagem) · `assets-migrate-schema --apply` (sidecars v1→v2) · `assets-catalog build|check|export --campaign C|migrate [--apply --confirm <sha1> | --rollback <journal>]` (catálogo por sha1 em `C:/Users/mathe/Videos/biblioteca/_catalogo`; domínio da campanha vem do mapa `domains:` em `settings/campaigns.yaml`) |
| Baixar B-roll de um clipe | `clippia download-asset --campaign <c> --clip C## --url <link> --start <s> --dur <s> --note "o que aparece"` → `<campanha>/assets/<ep>/broll/<arquivo>` (assets são POR EPISÓDIO) + `assets/<ep>/_manifest/<arquivo>.meta.json` + `<arquivo>.frames.jpg` + `manifesto.json`; referencie no `clip.json` (`broll[].file`) como `asset:<sha12>` (12 primeiros chars do sha1 no manifesto; caminho absoluto também vale) (ler a folha, preencher `visual.tags`/`visual.description`, `defaults.ai_generated`, `visual.read_by` — schema `video-meta/2`, campos em inglês; B-roll: ≤ 2 s na tela, 1 a cada 15 s no mínimo; o pré-voo lista os slots) |
| Criar campanha nova | `clippia campaign-init --campaign <apelido>` (apelido de `settings/campaigns.yaml` ou caminho relativo) → cria `bruto/ cortes/ transcricao/ documentos/ assets/ identidade/ .clippia/`; nenhuma CLI cria o apelido, ele é editado no YAML |
| Baixar o episódio | `clippia download-episode --campaign <c> --url <link>` → `bruto/` (só por pedido explícito do usuário) |
| Referências de estilo | `clippia ref-add <url> --slug x` · `ref-analyze x` · `ref-style` |
| IA (NVIDIA direto, qualquer modelo) | `clippia llm-ping` · `clippia llm-models-refresh` · `clippia swarm run --campaign <c> [--episode <id> ou all]` · `clippia swarm metrics` (gera `documentos/moments.md`, só nota, sem portão) |
| Produção em massa / post | `clippia swarm make --campaign <c> --ids m001,m002 [--render] [--no-camera]` (receita `simple-plus` + `broll.md`; `--no-camera` grava a decisão no spec e libera render sem refs de câmera; falha em qualquer id = exit≠0, estado gravado antes do spec reutiliza o mesmo id) · `clippia swarm post --campaign <c> --clip C##` · **pós-envio obrigatório:** `clippia --json contentrewards-links --campaign <c> --clip C##` (links públicos; ver seção abaixo; `contentrewards` é alias) |

Campanha `fortnite-creative`: use `--recipe gaming/split-uefn` (webcam em cima, gameplay embaixo, título via HyperFrames,
sem logo). `--hook "LINHA 1|LINHA 2"` em inglês com EXTRAEMILY/EMIRU e ≤24 caracteres por linha. Legenda desligada por
padrão; para ligar, coloque `"overrides": {"captions": {"enabled": true}}` no `clip.json`. As lives ficam em `bruto/` e são
declaradas em `documentos/fontes.yaml` (`raw.mp4` = download da live, `edited.mp4` = exportado). Com 2+ lives, `--episode`
é obrigatório; os tempos dos momentos são relativos ao arquivo escolhido (offset em `fontes.yaml`).

## Content Rewards — passo obrigatório pós-envio (regra dos 30 min)

Regra do usuário: **sempre 30 minutos após o envio/postagem, o clipe precisa estar cadastrado no Content Rewards**. Todo `clippia post-send --confirm` termina assim, sem pular etapa:

1. `clippia --json contentrewards-links --campaign <c> --clip C##` (somente leitura; `--wait 180` padrão, `--wait 0` = uma consulta; alias `contentrewards`). Ele lê `.clippia/postiz/C##.json`, consulta o `posts:list` do Postiz e devolve em `dados`: `links` prontos por plataforma, `estado`/`published_at` por plataforma, `deadline` (= `deadline_utc`; envio gravado no registro + 30 min, com `deadline_local`) e `pendentes` com motivo. **Exit ≠0 = restou pendente** (links parciais vêm em `dados.links` mesmo assim).
2. **Submissão automática (sem IA no loop):** `clippia --json contentrewards-links --campaign <c> --clip C## --submit [--tiktok-url <url>] [--campaign-id <uuid>]` — depois de coletar, o próprio comando submete cada link publicado via `POST /api/submission/submissions` executado **dentro da página logada** (Edge com perfil persistente dedicado `.clippia/edge-cr-profile`, via CDP; nenhum cookie é lido/impresso). Comprovantes por plataforma em `dados.submissoes` (id do cadastro ou erro nomeado) e ledger `contentrewards_submissoes` no registro `.clippia/postiz/C##.json`. Dedupe em camadas: candidate-videos do servidor (`submitted_here` pula) + ledger local; duplicata residual é rejeitada pelo servidor (`duplicate_post`). `--dry-run` imprime os POSTs que seriam enviados, sem submeter nada. Falha de uma plataforma não impede as outras; TikTok faltante sai em `pendentes` com exit ≠0 sem derrubar o resto.
   - **Pré-requisito — login único:** na primeira vez (ou se expirar), o usuário roda `clippia contentrewards-links --campaign <c> --clip C## --login --campaign-id <uuid>` e entra no navegador que abre (e-mail+código ou Google; código/2FA é do usuário). Sem login o `--submit` sai ≠0 com `erro_submissao=login_necessario` e **não tenta nenhum POST**.
   - UUID da campanha: `--campaign-id` ou `contentrewards.campaign_id`/`.url` em `campanha.json` (Double Coverage/Sean O'Malley: `4ea59b0e-dce1-4e30-bec6-f80164410c89`).
3. **TikTok:** enquanto o app do Postiz não for aprovado (`ERROR App not approved for public posting`), o TikTok é manual via TikTok Studio; com o link em mãos, feche a pendência rodando o coletor com `--tiktok-url <url>` (vale junto com `--submit`).
4. **Fallback (login expirado ou submissão automática indisponível):** entregue ao usuário os `dados.links` prontos + o `deadline_local` exato, para colar em <1 min no navegador logado, e reporte isso como pendente — nunca diga que cadastrou sem comprovante (`dados.submissoes`).
5. Reporte ao fim: links cadastrados por plataforma + comprovante (snapshot) ou o fallback acionado.

Para qualquer flag que não souber, `clippia <comando> --help` — não abra o `.py` para adivinhar.

## Como ler a saída sem gastar tokens

1. Comece com `clippia --compact ...` ou `clippia --json ...`. Só abra o log completo se o resumo for insuficiente.
2. Em `--json`, leia `dados` antes de `resumo`: são campos reais, não texto.
3. Para inspecionar um clipe, use `clippia words`/`clip-score` em vez de `Get-Content` de transcrição inteira.
4. Para pré-voo, leia **só** `cortes/C##/_fontes/<v>/preflight.md` (ou o resumo do `--json`), não o `.mp4`, não o episódio inteiro.
5. Nunca faça echo/print de `.env`, `OPENROUTER_API_KEY` ou outras chaves.

## Pré-voo: promessa e limites

- Antes de renderizar clipe novo/alterado, rode `/clip-preflight` e o comando com `--preflight-only`. ERRO no `preflight.md` bloqueia; `--ignore-preflight` só com decisão explícita do usuário.
- **O exit code de `--preflight-only` ainda é 0 mesmo com ERROs.** Leia os ERROs no arquivo/`--json`; não use o código de saída como veredito. (Exceção: `swarm make --ids` sai ≠0 quando qualquer id **falha** — `reprovado_no_preflight` continua exit 0 e se lê no `preflight.md`.)
- Validação de interlúdios tem uma porta única (`validate_interludes`): o mesmo spec dá o mesmo resultado no pré-voo e no render. Se um render ainda barrar depois de pré-voo limpo, isso é bug — reporte, não contorne.
- Corte estendido (≥4 trechos **e** ≥40 s) sem `phases` no `clip.json` agora dá ERRO `fases_obrigatorias`.
- **Hook de tela em frase normal (todas as receitas):** a caixa vem de `hook.case` na receita (ponto único `captions.build_ass`; default `asis` = texto do spec como autorado, `upper` só se a receita declarar — spec legado já maiúsculo não muda). Autore o hook em sentence case **prometendo o payoff do final** (fecha hook→setup→tension→payoff); sem palavra de conteúdo em comum com o `payoff`, o pré-voo emite AVISO `hook_sem_payoff`. Título do post: regra humanizer/SEO em `creator_v4`, não duplicar aqui.
- `sem_janela_camera` é AVISO quando um trecho tocado não tem janela em `cameras.json` (camera.plan não aplicado).
- **B-roll na `dark-motivation`:** default `broll.cada_s=17` (v6) — 2 inserts espaçados num clipe ≤25s passam; sem nenhum broll continua ERRO `broll_obrigatorio`, e gancho/emendas seguem guardados (`broll_no_gancho`/`broll_na_emenda`).
- **Tempo morto (`dead_air` na receita, ex.: `dark-motivation`):** na montagem do spec, silêncios entre falas maiores que `min_gap_s` (0,45 s) encolhem para `keep_s` (0,25 s) com bordas no vale de áudio; o que saiu fica em `dead_air_report` e `parts_map`/`phases` já nascem pós-corte. Sem a chave na receita, desligado.
- **Câmera em receita com tracking:** bloco wide com 2+ rostos não segue rosto — usa `spec.cameras` (`[de, ate, cx]` da origem) ou cai no `default_cx` central. Wide de podcast pede janela explícita com o cx (medido no frame) de quem fala; `tracking_sem_rosto_ok` só libera o crop central e já entregou falante fora do quadro — conferir frames do MP4 final antes de entregar.
- **Grade de cor, moldura e cortina (`dark-motivation`):** broll recortado dentro da janela 4:5 em modo `fit` (asset inteiro na caixa, sem crop lateral), grade por cima do conteúdo, moldura (barras/cantos, mesmo raio da máscara original) e cortina de abertura (smootherstep) por cima do compósito; marca d'água (−10% global no ponto único do V40) e legenda ficam limpos por último.

## Regras duras do projeto (valem mais que a conveniência)

- Saídas em `C:\Users\mathe\Videos\Cortes\<tipo>\<influenciador>\<campanha>\`: `bruto/` (fontes, só leitura), `cortes/C##/` (únicos gerados), `transcricao/`, `documentos/REGRAS.md` + `documentos/fontes.yaml`, `assets/`, e `.clippia/` (runs/cache/config, gravado pelo sistema). Fonte única: `settings/*.yaml`. Nenhuma flag de CLI muda output.
- `bruto/` (e o legado `content/**/raw/`) é **somente leitura**; nunca escrever, mover ou apagar nada, nem alterar `.llc` original. `content/` é legado e local/gitignored.
- Regras de marca, hashtags, logo e câmera são **por campanha** (`documentos/REGRAS.md` + `.clippia/campanha.json` da campanha em foco). Não herdar de outra.
- Sem vídeo/imagem/voz gerados por IA, sem imagem negativa/enganosa do convidado, texto de tela em inglês.
- Não há receita padrão obrigatória (a receita vem da campanha/decisão do usuário). Nunca sobrescreva uma versão entregue — crie `-a`, `-b`, ...
- Não apagar nada (incluindo cache) sem confirmação do usuário.

## Resposta esperada

Ao executar algo, reporte: comando `clippia ...` usado, caminhos gerados, o que falhou e o que ficou pendente. Se uma sugestão sua envolver `py -3.12 ... app/run.py`, converta antes de enviar.
